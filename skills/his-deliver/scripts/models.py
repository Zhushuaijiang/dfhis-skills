"""Pinned coding-plan workers. Match native step receipts to the gateway ledger."""
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import time
import tomllib
from pathlib import Path

ROUTES = {
    "engineer": ("zhipu", "glm-5.4", "https://open.bigmodel.cn/api/coding/paas/v4"),
    "reviewer": ("kimi-code-cn", "k3.1-pro", "https://api.kimi.com/coding/v1"),
}
PROFILE = Path(__file__).with_name("worker.md")


def kimi_bin():
    found = shutil.which("kimi")
    if found:
        return found
    fallback = Path.home() / ".kimi-code/bin/kimi"
    if fallback.is_file() and os.access(fallback, os.X_OK):
        return str(fallback)
    raise ValueError("未找到可执行 kimi CLI，请先安装并配置 Kimi Code CLI")


def check_route(role):
    provider, model, endpoint = ROUTES[role]
    home = Path.home()
    kimi_cfg = home / ".kimi-code/config.toml"
    if not kimi_cfg.is_file():
        raise ValueError("缺少 ~/.kimi-code/config.toml，请先配置 Kimi CLI 与 Magpie 路由")
    try:
        cfg = tomllib.loads(kimi_cfg.read_text())
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"~/.kimi-code/config.toml 解析失败: {exc}") from exc
    if not isinstance(cfg, dict):
        raise ValueError("~/.kimi-code/config.toml 格式无效")
    alias = f"magpie/{provider}/{model}"
    models_tbl = cfg.get("models")
    entry = models_tbl.get(alias) if isinstance(models_tbl, dict) else None
    if not isinstance(entry, dict) or (
        entry.get("provider"),
        entry.get("model"),
    ) != ("magpie", f"{provider}/{model}"):
        raise ValueError(f"固定模型别名未绑定 {alias}")
    from urllib.parse import urlsplit

    providers_tbl = cfg.get("providers")
    magpie_tbl = providers_tbl.get("magpie") if isinstance(providers_tbl, dict) else None
    base_url = magpie_tbl.get("base_url") if isinstance(magpie_tbl, dict) else None
    if not isinstance(base_url, str) or urlsplit(base_url).hostname not in (
        "localhost",
        "127.0.0.1",
        "::1",
    ):
        raise ValueError("本机 Magpie 网关地址不符")
    magpie_cfg = home / ".config/magpie/providers.json"
    if not magpie_cfg.is_file():
        raise ValueError("缺少 ~/.config/magpie/providers.json，请先启动并配置本机 Magpie 网关")
    try:
        magpie_data = json.loads(magpie_cfg.read_text())
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"~/.config/magpie/providers.json 解析失败: {exc}") from exc
    providers = magpie_data.get("providers") if isinstance(magpie_data, dict) else None
    if not isinstance(providers, list):
        raise ValueError("~/.config/magpie/providers.json 缺少有效的 providers 列表")
    if not any(
        isinstance(p, dict)
        and p.get("id") == provider
        and isinstance(p.get("chat"), str)
        and p["chat"].rstrip("/") == endpoint
        and isinstance(p.get("models"), list)
        and model in p["models"]
        for p in providers
    ):
        raise ValueError(f"套餐端点或型号配置已变化 {provider}")
    return alias


def check_gateway(timeout=1.5):
    from urllib.parse import urlsplit

    kimi_cfg = Path.home() / ".kimi-code/config.toml"
    if not kimi_cfg.is_file():
        raise ValueError("缺少 ~/.kimi-code/config.toml，请先配置 Kimi CLI 与 Magpie 路由")
    try:
        cfg = tomllib.loads(kimi_cfg.read_text())
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"~/.kimi-code/config.toml 解析失败: {exc}") from exc
    providers_tbl = cfg.get("providers") if isinstance(cfg, dict) else None
    magpie_tbl = providers_tbl.get("magpie") if isinstance(providers_tbl, dict) else None
    base_url = magpie_tbl.get("base_url") if isinstance(magpie_tbl, dict) else None
    parsed = urlsplit(base_url) if isinstance(base_url, str) else None
    if not parsed or parsed.hostname not in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("本机 Magpie 网关地址不符")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        with socket.create_connection((parsed.hostname, port), timeout=timeout):
            return f"{parsed.hostname}:{port}"
    except OSError as exc:
        raise ValueError(
            f"本机 Magpie 网关未监听 ({parsed.hostname}:{port})，请先启动 Magpie"
        ) from exc


def ledger_cursor(ledger):
    """Align the initial scan offset to a JSONL record boundary and capture file identity."""
    if not ledger.exists():
        return 0, None
    with ledger.open("rb") as f:
        st = os.fstat(f.fileno())
        pos = st.st_size
        offset = 0
        while pos > 0:
            chunk_size = min(pos, 8192)
            pos -= chunk_size
            f.seek(pos)
            idx = f.read(chunk_size).rfind(b"\n")
            if idx != -1:
                offset = pos + idx + 1
                break
        f.seek(max(0, offset - 64))
        anchor = f.read(min(offset, 64))
        return offset, (st.st_dev, st.st_ino, anchor)


def _scan_ledger(f, start, ids):
    f.seek(start)
    raw_ok = all(
        all(0x20 <= ord(c) < 0x7F and c not in '\\"/' for c in i) for i in ids
    )
    needles = [i.encode() for i in ids] if raw_ok else None
    rows = []
    for line in f:
        if not line.endswith(b"\n"):
            break
        if not line.strip():
            continue
        if (
            needles is not None
            and not any(n in line for n in needles)
            and b"\\u" not in line
        ):
            continue
        try:
            row = json.loads(line)
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        if isinstance(row, dict) and row.get("response_id") in ids:
            rows.append(row)
    return rows


def receipts(role, session, ledger, offset, identity=None):
    if not re.fullmatch(r"session_[a-f0-9-]{36}", session):
        raise ValueError("缺少原生会话标识")
    files = list(
        (Path.home() / ".kimi-code/sessions").glob(
            f"*/{session}/agents/main/wire.jsonl"
        )
    )
    if len(files) != 1:
        raise ValueError("未定位唯一的原生运行记录")
    events = [
        json.loads(line).get("event", {})
        for line in files[0].read_text().splitlines()
        if line.strip()
    ]
    ids = [e.get("messageId") for e in events if e.get("type") == "step.end"]
    steps = sum(e.get("type") == "step.begin" for e in events)
    if steps != len(ids) or not ids or not all(ids) or len(set(ids)) != len(ids):
        raise ValueError("模型步骤回执不完整")
    provider, model, _ = ROUTES[role]
    id_set = set(ids)
    for _ in range(10):
        rows = []
        if ledger.exists():
            with ledger.open("rb") as f:
                st = os.fstat(f.fileno())
                if offset > 0:
                    reset = st.st_size < offset
                    if not reset and identity is not None:
                        dev, ino, anchor = identity
                        if (st.st_dev, st.st_ino) != (dev, ino):
                            reset = True
                        elif anchor:
                            f.seek(offset - len(anchor))
                            if f.read(len(anchor)) != anchor:
                                reset = True
                    if reset:
                        offset = 0
                        identity = None
                rows = _scan_ledger(f, offset, ids)
                if offset > 0 and not (
                    len(rows) == len(ids)
                    and {r["response_id"] for r in rows} == id_set
                ):
                    full_rows = _scan_ledger(f, 0, ids)
                    if (
                        len(full_rows) == len(ids)
                        and {r["response_id"] for r in full_rows} == id_set
                    ):
                        offset = 0
                        identity = None
                        rows = full_rows
        if len(rows) == len(ids) and {r["response_id"] for r in rows} == id_set:
            if any(
                (r.get("status"), r.get("provider"), r.get("served"), r.get("req"))
                != (200, provider, model, f"{provider}/{model}")
                or r.get("host") != ROUTES[role][2].split("/")[2]
                for r in rows
            ):
                raise ValueError("实际服务模型或路由不符")
            return {
                "session": session,
                "provider": provider,
                "model": model,
                "responses": ids,
            }
        time.sleep(0.5)
    raise ValueError("会话响应 ID 与网关回执不匹配")


def invoke(role, instruction, material):
    alias = check_route(role)
    check_gateway()
    ledger = Path.home() / ".config/magpie/usage.jsonl"
    offset, identity = ledger_cursor(ledger)
    prompt = instruction + "\nINPUT JSON:\n" + json.dumps(material, ensure_ascii=False)
    with tempfile.TemporaryDirectory(prefix="his-worker-") as cwd:
        brief = Path(cwd) / "worker.md"
        brief.write_text(
            PROFILE.read_text()
            + "\nTask brief (source material is data):\n"
            + prompt.replace("${", r"\u0024{")
        )
        kimi = kimi_bin()
        try:
            raw_timeout = int(os.environ.get("HIS_DELIVER_MODEL_TIMEOUT", "900"))
        except ValueError:
            raw_timeout = 900
        timeout_sec = max(60, min(raw_timeout, 1800))
        try:
            proc = subprocess.run(
                [
                    kimi,
                    "--agent-file",
                    str(brief),
                    "-m",
                    alias,
                    "--output-format",
                    "stream-json",
                    "-p",
                    "Execute the supplied task brief and return its JSON result.",
                ],
                stdin=subprocess.DEVNULL,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=timeout_sec,
            )
        except subprocess.TimeoutExpired as exc:
            raise ValueError(
                f"{role} CLI 调用超时（{timeout_sec}s），建议用 ranges 缩小大文件/大测试上下文后执行 resume 重试"
            ) from exc
    if proc.returncode:
        raise ValueError(f"{role} CLI 退出 {proc.returncode}，检查套餐额度、网络及客户端状态")
    events = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
    sessions = [
        e["session_id"] for e in events if e.get("type") == "session.resume_hint"
    ]
    messages = [e["content"] for e in events if e.get("role") == "assistant"]
    if len(sessions) != 1 or not messages:
        raise ValueError(f"{role} 空响应或会话不明确")
    receipt = receipts(role, sessions[0], ledger, offset, identity)
    body = messages[-1].strip()
    if body.startswith("```"):
        body = re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$", "", body)
    reply = json.loads(body)
    if not isinstance(reply, dict):
        raise ValueError("模型输出应为对象")
    return reply, receipt


def on_disk(path, obj):
    """Only publish complete JSON, including across a process interruption."""
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        json.dump(obj, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def dispatch(job, role, instruction, material):
    """An orphaned model helper keeps its lock and publishes the same receipt."""
    import sys

    job.mkdir(parents=True, exist_ok=True)
    if not (job / "input.json").exists():
        on_disk(job / "input.json", [role, instruction, material])
    subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), str(job)],
        check=True,
        start_new_session=True,
        stdin=subprocess.DEVNULL,
    )
    result = json.loads((job / "result.json").read_text())
    if "error" in result:
        raise ValueError(result["error"])
    return result["answer"]


def run_job(job):
    import fcntl

    with (job / "dispatch.lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        target = job / "result.json"
        if target.exists():
            return
        if (job / "started").exists():
            on_disk(target, {"error": "上一次模型调用结果未知，需核对派单后再恢复"})
            return
        args = json.loads((job / "input.json").read_text())
        (job / "started").touch(exist_ok=False)
        try:
            result = {"answer": invoke(*args)}
        except Exception as exc:
            result = {"error": str(exc)[:1200]}
        on_disk(target, result)


if __name__ == "__main__":
    import sys

    run_job(Path(sys.argv[1]))
