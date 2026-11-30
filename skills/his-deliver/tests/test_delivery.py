import copy
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import deliver as d
import models
import workspace as ws


class DeliveryTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.run = self.root / "PILOT-7" / "his-deliver"
        self.run.mkdir(parents=True)
        self.source = self.run.parent / "requirement.md"
        self.source.write_text("accept value 2")
        self.db = d.connect(self.run)
        self.addCleanup(self.db.close)
        d.prepare(self.db, self.run, self.source)
        repo = self.root / "input"
        repo.mkdir()
        ws.git(repo, "init", "-q")
        (repo / "entry.py").write_text("value=1\n")
        ws.git(repo, "add", "entry.py")
        ws.git(
            repo,
            "-c",
            "user.name=T",
            "-c",
            "user.email=t@localhost",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-qm",
            "base",
        )
        self.base = ws.git(repo, "rev-parse", "HEAD").strip()
        self.plan = {
            "repos": {
                "app": {
                    "path": str(repo),
                    "base": self.base,
                    "files": ["entry.py"],
                    "write": ["entry.py"],
                }
            },
            "checks": [
                {
                    "id": "behavior",
                    "repo": "app",
                    "argv": [
                        sys.executable,
                        "-c",
                        "from entry import value; assert value==2",
                    ],
                }
            ],
            "acceptance": [
                dict(
                    source="ticket",
                    given="fresh import",
                    entry="entry",
                    action="read value",
                    expected="2",
                    counterexample="1",
                    checks=["behavior"],
                )
            ],
        }
        self.steps = []

    def submit(self):
        s = d.load(self.db)
        d.submit(self.db, self.plan, s["version"], s["revision"])

    def worker(self, role, instruction, material):
        self.steps.append(instruction.split()[0])
        if role == "engineer":
            reply = {
                "edits": [{"file": "app/entry.py", "old": "value=1", "new": "value=2"}]
            }
        elif instruction == d.RISK:
            self.assertEqual(set(material), {"original"})
            reply = {"risk": "cached value may be 1"}
        else:
            reply = {
                "verdict": "pass",
                "findings": [],
                "rationale": "assertion observes 2",
                "check": "behavior",
            }
        return reply, {"model": "fixture", "session": str(len(self.steps))}

    def test_complete_versions_and_stale_artifacts(self):
        self.submit()
        d.work(self.run, self.worker)
        s = d.status(self.db)
        self.assertEqual(s["stage"], "ready")
        self.assertEqual(self.steps, ["Implement", "Using", "R1", "R2"])
        self.assertNotEqual(s["heads"]["app"], self.base)
        self.assertEqual(
            self.base, ws.git(self.root / "input", "rev-parse", "HEAD").strip()
        )
        self.assertEqual(len(s["evidence"]), 2)
        log = Path(s["evidence"][0]["log"])
        log.write_text("altered")
        self.assertEqual(d.status(self.db)["stage"], "stale")

    def test_stale_source_and_revision(self):
        self.submit()
        self.source.write_text("changed")
        d.work(self.run, self.worker)
        self.assertFalse(self.steps)
        self.assertEqual(d.status(self.db)["stage"], "stale")
        d.prepare(self.db, self.run, self.source)
        self.assertEqual(d.status(self.db)["stage"], "analysis")
        with self.assertRaises(ValueError):
            d.submit(self.db, self.plan, 1, "old")

    def test_duplicate_submit_and_conflicting_plan(self):
        s = d.load(self.db)
        self.submit()
        d.submit(self.db, self.plan, s["version"], s["revision"])
        self.assertEqual(d.load(self.db)["version"], 2)
        changed = copy.deepcopy(self.plan)
        changed["acceptance"][0]["expected"] = "different"
        with self.assertRaises(ValueError):
            d.submit(self.db, changed, s["version"], s["revision"])

    def test_partial_edit_never_published(self):
        self.submit()

        def broken(*args):
            return {
                "edits": [
                    {"file": "app/entry.py", "old": "value=1", "new": "changed"},
                    {"file": "app/outside.py", "old": None, "new": "new"},
                ]
            }, {}

        d.work(self.run, broken)
        s = d.load(self.db)
        self.assertEqual(s["heads"]["app"], self.base)
        self.assertEqual(s["stage"], "blocked")
        s.update(stage=s["retry"])
        d.save(self.db, s, "resume")
        d.work(self.run, self.worker)
        self.assertEqual(d.status(self.db)["stage"], "ready")

    def test_concurrent_worker_does_not_dispatch(self):
        self.submit()
        with d.lock(self.run):
            d.work(self.run, self.worker)
        self.assertFalse(self.steps)
        self.assertEqual(d.load(self.db)["stage"], "implement")

    def test_r2_finding_requires_new_candidate_and_both_reviews(self):
        self.submit()
        attempts = []

        def review(role, instruction, material):
            if instruction.startswith("R2") and not attempts:
                attempts.append("issue")
                return (
                    dict(
                        verdict="fix",
                        findings=["Add regression comment"],
                        rationale="fixture",
                        check="behavior",
                    ),
                    {},
                )
            if role == "engineer" and attempts:
                return {
                    "edits": [
                        {
                            "file": "app/entry.py",
                            "old": "value=2",
                            "new": "value=2 # reviewed",
                        }
                    ]
                }, {}
            return self.worker(role, instruction, material)

        d.work(self.run, review)
        s = d.status(self.db)
        self.assertEqual(s["stage"], "ready")
        self.assertEqual(s["rounds"], 2)
        self.assertEqual([r["phase"] for r in s["reviews"]], ["r1", "r2", "r1", "r2"])
        self.assertNotEqual(s["reviews"][0]["versions"], s["heads"])
        self.assertTrue(all(e["versions"] == s["heads"] for e in s["evidence"]))

    def test_no_progress_returns_to_analyst(self):
        self.submit()
        d.work(self.run, lambda *a: ({"edits": []}, {}))
        s = d.load(self.db)
        self.assertEqual(s["stage"], "revision")
        self.assertEqual(s["rounds"], 2)
        self.assertFalse(s["reviews"])

    def test_privileged_file_and_symlink_rejected(self):
        repo = self.root / "input"
        for name in ("../file", ".GiT/config", "/tmp/no"):
            with self.assertRaises(ValueError):
                ws.safe_file(repo, name)
        (repo / "symlink").symlink_to(self.source)
        with self.assertRaises(ValueError):
            ws.safe_file(repo, "symlink")

    def test_candidate_changes_invalidate_ready(self):
        self.submit()
        d.work(self.run, self.worker)
        (self.run / "code/app/extra").touch()
        self.assertEqual(d.status(self.db)["stage"], "stale")

    def test_checker_cannot_overwrite_evidence_or_run_state(self):
        self.plan["checks"][0]["argv"] = [
            sys.executable,
            "-c",
            f'open({str(self.source)!r},"w").write("unsafe")',
        ]
        self.submit()
        d.work(self.run, lambda *a: ({"edits": []}, {}))
        self.assertEqual(self.source.read_text(), "accept value 2")
        self.assertNotEqual(d.status(self.db)["stage"], "ready")

    def test_dispatch_completion_is_idempotent(self):
        job = self.root / "job"
        job.mkdir()
        models.on_disk(job / "input.json", ["engineer", "task", {}])
        with patch.object(
            models, "invoke", return_value=[{"edits": []}, {"model": "fixture"}]
        ) as model:
            models.run_job(job)
            models.run_job(job)
            model.assert_called_once()

    def test_interrupted_dispatch_requires_reconciliation(self):
        job = self.root / "job"
        job.mkdir()
        (job / "started").touch()
        models.run_job(job)
        self.assertIn("结果未知", json.loads((job / "result.json").read_text())["error"])

    def test_route_identity_checks_server_receipt(self):
        session = "session_00000000-0000-0000-0000-000000000000"
        wire = (
            self.root
            / ".kimi-code/sessions/project"
            / session
            / "agents/main/wire.jsonl"
        )
        wire.parent.mkdir(parents=True)
        wire.write_text(
            '{"event":{"type":"step.begin"}}\n{"event":{"type":"step.end","messageId":"test-id"}}\n'
        )
        ledger = self.root / "usage"
        row = {
            "response_id": "test-id",
            "status": 200,
            "provider": "zhipu",
            "host": "open.bigmodel.cn",
            "served": "other",
            "req": "zhipu/glm-5.4",
        }
        with patch.object(Path, "home", return_value=self.root):
            ledger.write_text(json.dumps(row) + "\n")
            with self.assertRaisesRegex(ValueError, "模型或路由"):
                models.receipts("engineer", session, ledger, 0)
            row["served"] = "glm-5.4"
            ledger.write_text(json.dumps(row) + "\n")
            receipt = models.receipts("engineer", session, ledger, 0)
            self.assertEqual(receipt["responses"], ["test-id"])

    def test_ledger_offset_and_partial_concurrent_append(self):
        session = "session_11111111-1111-1111-1111-111111111111"
        wire = (
            self.root
            / ".kimi-code/sessions/project"
            / session
            / "agents/main/wire.jsonl"
        )
        wire.parent.mkdir(parents=True)
        wire.write_text(
            '{"event":{"type":"step.begin"}}\n{"event":{"type":"step.end","messageId":"my-id"}}\n'
        )
        ledger = self.root / "usage.jsonl"
        self.assertEqual(models.ledger_cursor(ledger), (0, None))

        prev = json.dumps({"response_id": "prev-id", "status": 200}) + "\n"
        other_full = (
            json.dumps(
                {"response_id": "other-id", "note": "并发写入"}, ensure_ascii=False
            )
            + "\n"
        )
        split = len(other_full.encode()) // 2
        other_bytes = other_full.encode()
        # Process B has only written the first half of its JSONL row when A starts.
        ledger.write_bytes(prev.encode() + other_bytes[:split])
        offset, identity = models.ledger_cursor(ledger)
        self.assertEqual(offset, len(prev.encode()))

        mine = (
            json.dumps(
                {
                    "response_id": "my-id",
                    "status": 200,
                    "provider": "zhipu",
                    "host": "open.bigmodel.cn",
                    "served": "glm-5.4",
                    "req": "zhipu/glm-5.4",
                }
            )
            + "\n"
        ).encode()

        # First poll sees Process B's partial row + partial own row; retry sees completed lines.
        polls = []

        def finish_writes(_delay):
            polls.append(1)
            if len(polls) == 1:
                with ledger.open("ab") as f:
                    f.write(other_bytes[split:] + mine[:12])
            else:
                with ledger.open("ab") as f:
                    f.write(mine[12:])

        with (
            patch.object(Path, "home", return_value=self.root),
            patch.object(models.time, "sleep", side_effect=finish_writes),
        ):
            receipt = models.receipts("engineer", session, ledger, offset, identity)
            self.assertEqual(receipt["responses"], ["my-id"])
            self.assertEqual(len(polls), 2)

            # Even a mid-UTF-8 unaligned offset skips the damaged suffix and still matches.
            mid_utf8 = len(prev.encode()) + other_bytes.index("并".encode()) + 1
            receipt2 = models.receipts("engineer", session, ledger, mid_utf8)
            self.assertEqual(receipt2["responses"], ["my-id"])

            # Replacing the ledger with a larger file whose matching row precedes old offset.
            old_offset, old_identity = models.ledger_cursor(ledger)
            padding = (json.dumps({"response_id": "pad", "p": "x" * 200}) + "\n").encode()
            replacement = self.root / "usage.new.jsonl"
            replacement.write_bytes(mine + padding * 5)
            replacement.replace(ledger)
            self.assertGreater(ledger.stat().st_size, old_offset)
            receipt3 = models.receipts("engineer", session, ledger, old_offset, old_identity)
            self.assertEqual(receipt3["responses"], ["my-id"])

            # In-place truncation + refill larger than old offset resets via content anchor.
            cur_offset, cur_identity = models.ledger_cursor(ledger)
            new_pad = (json.dumps({"response_id": "new", "p": "y" * 200}) + "\n").encode()
            with ledger.open("wb") as f:
                f.write(mine + new_pad * 10)
            self.assertGreater(ledger.stat().st_size, cur_offset)
            receipt4 = models.receipts("engineer", session, ledger, cur_offset, cur_identity)
            self.assertEqual(receipt4["responses"], ["my-id"])

            # Same-inode rewrite preserving the 64-byte anchor at old_offset with matching row before it.
            keep_offset, keep_identity = models.ledger_cursor(ledger)
            anchor = keep_identity[2]
            prefix = mine + b" " * (keep_offset - len(mine) - len(anchor))
            with ledger.open("wb") as f:
                f.write(prefix + anchor + new_pad * 2)
            self.assertGreater(ledger.stat().st_size, keep_offset)
            receipt5 = models.receipts("engineer", session, ledger, keep_offset, keep_identity)
            self.assertEqual(receipt5["responses"], ["my-id"])

            # Observed truncation on poll 1 persists offset=0 even after file regrows past old offset.
            grow_polls = []

            def regrow(_delay):
                grow_polls.append(1)
                with ledger.open("wb") as f:
                    f.write(mine + new_pad * 10)

            old_off = ledger.stat().st_size
            ledger.write_bytes(b"")
            with patch.object(models.time, "sleep", side_effect=regrow):
                receipt6 = models.receipts("engineer", session, ledger, old_off)
            self.assertEqual(receipt6["responses"], ["my-id"])
            self.assertEqual(len(grow_polls), 1)

    def test_ignored_candidate_file_invalidates_ready(self):
        repo = self.root / "input"
        (repo / ".gitignore").write_text("*.ignored\n")
        ws.git(repo, "add", ".gitignore")
        ws.git(
            repo,
            "-c",
            "user.name=T",
            "-c",
            "user.email=t@localhost",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-qm",
            "add gitignore",
        )
        self.plan["repos"]["app"]["base"] = ws.git(repo, "rev-parse", "HEAD").strip()
        self.submit()
        d.work(self.run, self.worker)
        self.assertEqual(d.status(self.db)["stage"], "ready")
        (self.run / "code/app/local.ignored").write_text("injected")
        stale = d.status(self.db)
        self.assertEqual(stale["stage"], "stale")
        self.assertIn("候选工作区", stale["reason"])

    def test_tampered_or_missing_report_invalidates_ready(self):
        self.submit()
        d.work(self.run, self.worker)
        s = d.status(self.db)
        self.assertEqual(s["stage"], "ready")
        report = Path(s["report"])
        original_report = report.read_bytes()
        report.write_text('{"forged": true}')
        stale = d.status(self.db)
        self.assertEqual(stale["stage"], "stale")
        self.assertIn("交付报告", stale["reason"])
        report.unlink()
        self.assertEqual(d.status(self.db)["stage"], "stale")
        report.write_bytes(original_report)
        self.assertEqual(d.status(self.db)["stage"], "ready")

    def test_check_env_and_timeout_validation(self):
        good = copy.deepcopy(self.plan)
        good["checks"][0]["env"] = {"HIS_TEST_FLAG": "enabled"}
        good["checks"][0]["timeout"] = 30
        good["checks"][0]["argv"] = [
            sys.executable,
            "-c",
            "import os; from entry import value; assert value==2 and os.environ['HIS_TEST_FLAG']=='enabled'",
        ]
        self.plan = good
        self.submit()
        d.work(self.run, self.worker)
        self.assertEqual(d.status(self.db)["stage"], "ready")

        for bad_env in (
            {"HOME": "/tmp"},
            {"TMPDIR": "/tmp"},
            {"DYLD_INSERT_LIBRARIES": "/tmp/x.dylib"},
            {"LD_PRELOAD": "/tmp/x.so"},
            {"A=B": "x"},
            {"OK": "bad\x00val"},
            {"OK": 123},
        ):
            bad = copy.deepcopy(self.plan)
            bad["checks"][0]["env"] = bad_env
            with self.assertRaises(ValueError):
                ws.validate(bad)
        bad_argv = copy.deepcopy(self.plan)
        bad_argv["checks"][0]["argv"] = ["python3", "bad\x00arg"]
        with self.assertRaises(ValueError):
            ws.validate(bad_argv)
        for bad_timeout in (0, -5, True, 99999):
            bad = copy.deepcopy(self.plan)
            bad["checks"][0]["timeout"] = bad_timeout
            with self.assertRaises(ValueError):
                ws.validate(bad)

    def test_status_running_flag_and_edit_diagnostics(self):
        self.submit()
        self.assertFalse(d.status(self.db)["running"])
        alive = self.run / "worker.alive"
        holder = subprocess.Popen(
            [
                sys.executable,
                "-c",
                "import fcntl, sys, time; f=open(sys.argv[1],'a+b'); "
                "fcntl.flock(f, fcntl.LOCK_EX); print('locked', flush=True); time.sleep(30)",
                str(alive),
            ],
            stdout=subprocess.PIPE,
            text=True,
        )
        try:
            self.assertEqual(holder.stdout.readline().strip(), "locked")
            self.assertTrue(d.status(self.db)["running"])
        finally:
            holder.kill()
            holder.wait()
            holder.stdout.close()
        self.assertFalse(d.status(self.db)["running"])

        ws.checkout(self.run, self.plan, {"app": self.base})
        with self.assertRaisesRegex(ValueError, "app/entry.py.*匹配 0 次"):
            ws.edit(
                self.run,
                self.plan,
                [{"file": "app/entry.py", "old": "missing", "new": "x"}],
            )
        with self.assertRaisesRegex(ValueError, "repo/path"):
            ws.edit(
                self.run,
                self.plan,
                [{"file": "entry.py", "old": "value=1", "new": "value=2"}],
            )

    def test_doctor_and_issue_pattern(self):
        for ok_id in ("DFHIS-33276", "ORIGIN-12", "PILOT-7", "YGT-99"):
            self.assertIsNotNone(d.ISSUE_RE.fullmatch(ok_id))
        for bad_id in ("../DFHIS-1", "dfhis-1", "A-1", "DFHIS-1/x"):
            self.assertIsNone(d.ISSUE_RE.fullmatch(bad_id))
        with patch.object(Path, "home", return_value=self.root):
            report = d.doctor()
            self.assertFalse(report["ok"])
            self.assertFalse(report["checks"]["route_engineer"]["ok"])
            self.assertIn("config.toml", report["checks"]["route_engineer"]["error"])

            # Structurally malformed providers.json must report structured failure, never crash.
            kimi_cfg = self.root / ".kimi-code/config.toml"
            kimi_cfg.parent.mkdir(parents=True)
            kimi_cfg.write_text(
                '[providers.magpie]\nbase_url = "http://127.0.0.1:8787"\n'
                '[models."magpie/zhipu/glm-5.4"]\nprovider = "magpie"\nmodel = "zhipu/glm-5.4"\n'
            )
            magpie_cfg = self.root / ".config/magpie/providers.json"
            magpie_cfg.parent.mkdir(parents=True)
            for malformed in ("[]", '{"providers": {}}', "{not-json"):
                magpie_cfg.write_text(malformed)
                rep = d.doctor()
                self.assertFalse(rep["ok"])
                self.assertFalse(rep["checks"]["route_engineer"]["ok"])
                self.assertIn("providers.json", rep["checks"]["route_engineer"]["error"])

    def test_wait_run_returns_on_exit_or_timeout(self):
        self.submit()
        # Not running -> wait_run returns immediately with current active status.
        st = d.wait_run(self.run, timeout=5)
        self.assertEqual(st["stage"], "implement")
        self.assertFalse(st["running"])

        # While alive lock is held briefly, wait_run waits until it releases.
        alive = self.run / "worker.alive"
        holder = subprocess.Popen(
            [
                sys.executable,
                "-c",
                "import fcntl, sys, time; f=open(sys.argv[1],'a+b'); "
                "fcntl.flock(f, fcntl.LOCK_EX); print('locked', flush=True); time.sleep(0.3)",
                str(alive),
            ],
            stdout=subprocess.PIPE,
            text=True,
        )
        try:
            self.assertEqual(holder.stdout.readline().strip(), "locked")
            st2 = d.wait_run(self.run, timeout=5)
            self.assertFalse(st2["running"])
        finally:
            holder.wait()
            holder.stdout.close()

    def test_ranges_slicing_and_validation(self):
        repo = self.root / "input"
        (repo / "big.py").write_text("".join(f"line_{i} = {i}\n" for i in range(1, 21)))
        ws.git(repo, "add", "big.py")
        ws.git(
            repo,
            "-c",
            "user.name=T",
            "-c",
            "user.email=t@localhost",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-qm",
            "add big.py",
        )
        base = ws.git(repo, "rev-parse", "HEAD").strip()
        plan = copy.deepcopy(self.plan)
        plan["repos"]["app"]["base"] = base
        plan["repos"]["app"]["files"] = ["entry.py", "big.py"]
        plan["repos"]["app"]["ranges"] = {"big.py": [[1, 2], [18, 20]]}
        ws.validate(plan)
        ws.checkout(self.run, plan, {"app": base})
        src = ws.sources(self.run, plan)
        self.assertIn("line_1 = 1", src["app/big.py"])
        self.assertIn("line_20 = 20", src["app/big.py"])
        self.assertNotIn("line_10 = 10", src["app/big.py"])

        for bad_ranges in (
            {"not_in_files.py": [[1, 2]]},
            {"big.py": []},
            {"big.py": [[5, 3]]},
            {"big.py": [[0, 2]]},
            {"big.py": [[True, 2]]},
        ):
            bad = copy.deepcopy(plan)
            bad["repos"]["app"]["ranges"] = bad_ranges
            with self.assertRaises(ValueError):
                ws.validate(bad)

    def test_writable_full_paths_edit_retry_and_stale_feedback_cleared(self):
        self.submit()
        seen_materials = []
        impl_calls = [0]

        def scripted(role, instruction, material):
            seen_materials.append((role, instruction.split()[0], copy.deepcopy(material)))
            if role == "engineer":
                self.assertEqual(material["writable"], ["app/entry.py"])
                impl_calls[0] += 1
                if impl_calls[0] == 1:
                    # Trigger recoverable edit-match failure (must retry, not block)
                    return {
                        "edits": [{"file": "app/entry.py", "old": "nonexistent", "new": "value=2"}]
                    }, {"model": "fixture"}
                if impl_calls[0] == 2:
                    # Produce a candidate that fails verify first to populate feedback
                    self.assertTrue(any("待替换片段匹配 0 次" in f for f in material["feedback"]))
                    return {
                        "edits": [{"file": "app/entry.py", "old": "value=1", "new": "value=99"}]
                    }, {"model": "fixture"}
                # Round 3 fixes the code so verify passes
                self.assertTrue(any("behavior exit" in f for f in material["feedback"]))
                return {
                    "edits": [{"file": "app/entry.py", "old": "value=99", "new": "value=2"}]
                }, {"model": "fixture"}
            if instruction == d.RISK:
                return {"risk": "stale feedback must not reach reviewers"}, {"model": "fixture"}
            # R1 and R2 must NOT receive stale feedback after verify passes
            self.assertNotIn("feedback", material)
            return {
                "verdict": "pass",
                "findings": [],
                "rationale": "verified",
                "check": "behavior",
            }, {"model": "fixture"}

        d.work(self.run, scripted)
        s = d.status(self.db)
        self.assertEqual(s["stage"], "ready")
        self.assertEqual(s["feedback"], [])
        self.assertEqual(impl_calls[0], 3)

    def test_verify_symlinks_readonly_node_modules(self):
        repo = self.root / "input"
        nm = repo / "node_modules" / "demo-pkg"
        nm.mkdir(parents=True)
        (nm / "marker.txt").write_text("ok")
        self.plan["checks"][0]["argv"] = [
            sys.executable,
            "-c",
            "from pathlib import Path; "
            "assert Path('node_modules/demo-pkg/marker.txt').read_text() == 'ok'; "
            "import entry; assert entry.value == 2",
        ]
        self.submit()
        d.work(self.run, self.worker)
        self.assertEqual(d.status(self.db)["stage"], "ready")

    def test_gateway_liveness_check(self):
        import socket

        kimi_cfg = self.root / ".kimi-code/config.toml"
        kimi_cfg.parent.mkdir(parents=True)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv:
            srv.bind(("127.0.0.1", 0))
            port = srv.getsockname()[1]
            srv.listen(1)
            kimi_cfg.write_text(
                f'[providers.magpie]\nbase_url = "http://127.0.0.1:{port}"\n'
            )
            with patch.object(Path, "home", return_value=self.root):
                self.assertEqual(models.check_gateway(), f"127.0.0.1:{port}")
        # After socket closes, check_gateway must fail cleanly with actionable message
        with patch.object(Path, "home", return_value=self.root):
            with self.assertRaisesRegex(ValueError, "未监听"):
                models.check_gateway(timeout=0.5)
