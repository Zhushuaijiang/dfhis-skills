---
name: his-deliver
description: 在 Antigravity CLI（agy）中按多模型流水线交付云效需求（/his-deliver、his-deliver）：当前 Gemini 负责分析与验收合同，后台固定由 GLM-5.4 编码、Kimi 3.1 Pro 独立两轮评审，并校验真实网关回执与隔离沙箱测试证据。支持 doctor 环境自检、status 查询与 resume 断点接续。
---

# his-deliver — 多模型隔离交付流水线

入口脚本为本技能目录下的 `scripts/deliver.py`（Python 3.11+）。全局选项 `--root <云效目录>` 必须放在子命令之前，默认读取 `HIS_DELIVER_ROOT` 或 `~/workspace/yunxiao`。已有原生领取时沿用原工单目录与归档；业务候选仅落在工单隔离目录，不直接覆盖主代码仓，也不越权执行外部交接。

## 命令速查

```bash
SCRIPT="<skill_dir>/scripts/deliver.py"
python3 "$SCRIPT" doctor                                              # 首次使用或排障前检查本机依赖与固定路由
python3 "$SCRIPT" prepare <工单号> --source <脱敏快照文件>             # 锁定工单原文修订并初始化状态
python3 "$SCRIPT" submit <工单号> --plan <计划.json> --revision <rev> --expected-version <ver>
python3 "$SCRIPT" wait <工单号> --timeout 1800                        # 等待后台 worker 结束并返回最终状态 JSON
python3 "$SCRIPT" status <工单号>                                     # 只读查询阶段、running、候选与证据
python3 "$SCRIPT" resume <工单号>                                     # 恢复 blocked/stale 或接续中断的后台 worker
```

## 前置依赖

- 本机需具备 Python 3.11+、`git`、macOS `sandbox-exec`、`kimi` CLI，以及已启动的本机 Magpie 网关。
- `~/.kimi-code/config.toml` 与 `~/.config/magpie/providers.json` 必须绑定固定编码与评审路由：`magpie/zhipu/glm-5.4` 与 `magpie/kimi-code-cn/k3.1-pro`，并保留网关用量账本 `~/.config/magpie/usage.jsonl` 供回执核验。任何模型未核实或静默回退均会被拒收。

## 执行流程

1. **环境检查 / 查询 / 恢复**：收到 `doctor`、`status <工单号>` 或 `resume <工单号>` 时直接执行对应子命令并汇报 `stage`、`running`、`heads`、`reason`、`report` 及证据路径。
2. **工单取证与快照**：首次接单按 `yunxiao-requirement-archiver` 核对最新正文、评论与附件，整理仅含本单必要信息的**脱敏需求快照**（去掉患者隐私与凭据）写入工单目录，运行 `prepare`。若已有运行，先核对 `revision` 和阶段，不重复分析。
3. **分析与验收合同**：由当前 Gemini 阅读关联业务技能、真实用户入口、基线仓与既有测试（HIS 验证命令可参考 `his-workflow-harness`）。区分明确要求与待澄清冲突；关键口径冲突先暂停澄清。
4. **提交结构化计划**：将计划写入工单目录后调用 `submit`，提交后立即回读 `status` 确认进入后台执行。
   - `repos.<name>.path` 为本机基线仓绝对路径，`base` 为 40 位完整 commit SHA。
   - `files` 为传给外部模型的最小文本上下文，`write` 为允许修改的子集（允许列尚未创建的新文件）；对数千行的 HIS 大单体文件（如 `ServiceImpl.java` / 大型 `.vue`）及**数百行既有大测试类**，均建议用可选 `ranges: {"path": [[start, end], ...]}` 只提供关键行段与插入点上下文（`edit` 仍作用于完整文件，避免上下文过大导致单轮推理超时或触碰 500KB 上限）。涉及新建 Java/前端单测文件时，建议在 `files` 中附带 1 个同仓既有测试切片，或在验收说明里注明测试框架版本（如 JUnit 4 `org.junit.Test`）与关键 DTO getter。
   - `checks` 为可区分正确/错误行为的真实命令（以 `argv` 执行，各命令在干净浅克隆 + `sandbox-exec` 写隔离临时目录运行，退出码与日志 SHA-256 自动落盘）。执行器会自动为存在 `node_modules` 的前端仓挂载只读软链，并自动放行 `~/.gradle`、`~/.m2` 缓存及注入 `GRADLE_USER_HOME` / `-Djava.io.tmpdir=<tmp>`；Gradle 单测命令建议追加 `--offline --no-daemon --info`（让失败栈直接落盘给编码模型排错）；如需注入 `JAVA_HOME`、`PATH`（如 Node 18）、`TZ` 等只读环境变量，可在单条 check 中配置可选 `env`（禁止覆盖 `HOME`/`TMPDIR`/`DYLD_*`/`LD_*`）与 `timeout`（1–3600 秒）。多文件 Java 仓建议使用 `wait --timeout 1800`。
5. **等待完成与 Gemini 全仓终审（交付前必做）**：自动化任务或需整单闭环时，提交后调用 `wait <工单号>` 等待后台完成（勿手写轮询脚本）。到达 `stage=ready` 表示最终候选已完成单测/验收、`risk`、R1、R2 与复验，且工作区（含被忽略文件）、日志和 `delivery.json` 哈希均通过完整性校验。推送前由当前 Gemini 读取 `report`（`delivery.json`）与 `his-deliver/code/<repo>` 相对 `base` 的完整 `git diff`，结合全仓源码、关联 HIS 业务技能与云效最新评论做一次**全仓业务与影响面终审**：
   - 核查是否遗漏 `plan.files` 之外的关联调用方、变体页、前后端配对或数据变更 SQL；
   - 核查实现与工单最新口径完全一致、验收测试无水分、差异无无关文件或凭据/患者数据泄露。
   - 若终审发现阻断问题，不得绕过 `his-deliver` 手改业务仓，应补全 `files`/`write`/`checks` 重新 `submit` 闭环。
6. **自动提交推送与云效回写**：Gemini 全仓终审通过后，按 `yunxiao-requirement-archiver` 的 `references/delivery-workflow.md` 将 `his-deliver/code/<repo>` 中已验候选的精确差异落入工单交付工作区（`prepare_local_worktree.py` + `guard_code_edit.py`），核对最终 diff 与测试一致后执行提交、推送远端、上传附件/SQL、发表云效评论、回写结构化字段、流转 `开发测试` 并回读确认。模型回执缺失或 CLI 报错绝不可视作通过。

## 阶段与处置

| `stage` | 含义 | 处置 |
|---|---|---|
| `analysis` | 已 `prepare`，等待提交验收计划 | 完成分析并执行 `submit` |
| `implement` / `verify` / `risk` / `r1` / `r2` / `recheck` | 流水线执行中 | `running=true` 时等待即可；`running=false`（如终端或进程中断）执行 `resume` 接续 |
| `ready` | 全部检查与两轮独立评审通过 | 按 `heads` 与 `report`（`delivery.json`）进入后续交付 |
| `stale` | 原文快照、候选工作区、日志或交付报告已变化 | 原文变化则重新 `prepare` 并分析；其余情况可执行 `resume` 触发重新验证 |
| `blocked` | 工具/网络/额度/路由或编辑异常中断 | 查看 `reason` 排除环境或路由问题后执行 `resume` |
| `revision` | 连续相同失败、达五轮尝试或编码方提出需求冲突 | 结合 `feedback`/`evidence` 重新分析并提交新计划 |

## 计划格式示例

执行前替换为工单实际值：

```json
{
  "repos": {
    "app": {
      "path": "/absolute/path/to/repo",
      "base": "0123456789abcdef0123456789abcdef01234567",
      "files": ["src/fee.py", "tests/test_fee.py"],
      "write": ["src/fee.py"]
    }
  },
  "acceptance": [
    {
      "source": "工单第2条",
      "entry": "取消执行",
      "given": "已取消一笔费用",
      "action": "再次取消",
      "expected": "冲销明细保持一笔",
      "counterexample": "二次产生冲销行",
      "checks": ["cancel-twice"]
    }
  ],
  "checks": [
    {
      "id": "cancel-twice",
      "repo": "app",
      "argv": ["python3", "-m", "unittest", "tests.test_fee"],
      "env": {"TZ": "Asia/Shanghai"},
      "timeout": 300
    }
  ]
}
```
