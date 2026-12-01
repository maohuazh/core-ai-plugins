"""Regression tests for real CLI, failure propagation and session isolation."""

import concurrent.futures
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "hooks"))
from _lib import Finding
from _lib import gate_runner as runner
from _lib.session_state import read_gate_state, update_gate_state
import post_edit_gate
import stop_report


class TestGateFailures(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.file = self.root / "App.java"
        self.file.write_text("class App {}\n")
        self.config = self.root / ".claude/gates.toml"
        self.config.parent.mkdir()

    def cli(self, *args, env=None):
        return subprocess.run(
            [sys.executable, str(ROOT / "hooks/_lib/gate_runner.py"),
             "--project-root", str(self.root), "--json", *args],
            cwd=self.root, capture_output=True, text=True, env=env, timeout=15,
        )

    def test_documented_file_cli_works_from_another_directory(self):
        result = self.cli("--scope", "files", "--files", "App.java")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["result"], "passed")

    def test_cli_scanner_failure_is_exit_2_with_diagnostics(self):
        binary = self.root / "bin"
        binary.mkdir()
        scanner = binary / "ast-grep"
        scanner.write_text("#!/bin/sh\nif [ \"$1\" = --version ]; then exit 0; fi\necho 'simulated scanner failure' >&2\nexit 7\n")
        scanner.chmod(0o755)
        result = self.cli("--scope", "files", "--files", "App.java",
                          env=dict(os.environ, PATH=str(binary) + os.pathsep + os.environ["PATH"]))
        data = json.loads(result.stdout)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(data["result"], "incomplete")
        self.assertEqual(data["gate_statuses"]["ast-grep"], "error")
        self.assertIn("simulated scanner failure", data["findings"][0]["message"])

    def test_cli_honors_project_fbr_profile_without_flag(self):
        self.config.write_text('[profile]\nactive="fbr"\n')
        self.file.write_text("package app.test.kakfa;\npublic class App {}\n")
        result = self.cli("--scope", "files", "--files", "App.java")
        self.assertEqual(result.returncode, 0)  # This shape rule is a WARNING.
        self.assertTrue(any(f["rule_id"].startswith("shape-") for f in json.loads(result.stdout)["findings"]))

    def test_broken_project_config_is_not_default_success(self):
        self.config.write_text("[invalid TOML")
        result = self.cli("--scope", "files", "--files", "App.java")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["gate_statuses"], {"config": "error"})

    def test_no_files_is_incomplete_and_missing_explicit_file_is_error(self):
        result = self.cli("--scope", "files", "--files", "Missing.java")
        self.assertEqual(result.returncode, 2)
        self.file.unlink()
        result = self.cli("--scope", "all")
        self.assertEqual(json.loads(result.stdout)["result"], "incomplete")

    def test_unsupported_language_is_not_a_java_gate_pass(self):
        (self.root / "module.py").write_text("pass\n")
        result = self.cli("--scope", "files", "--files", "module.py")
        data = json.loads(result.stdout)
        self.assertEqual(data["result"], "incomplete")
        self.assertTrue(all(status == "not_run" for status in data["gate_statuses"].values()))

    def test_external_build_failure_and_project_cwd(self):
        (self.root / "gradlew").touch()
        script = self.root / "build.sh"
        script.write_text('#!/bin/sh\ntest -f ./gradlew || exit 2\necho "BUILD FAILED: assertions failed" >&2\nexit 1\n')
        script.chmod(0o755)
        with patch.object(runner, "GATES_DIR", self.root):
            findings, status = runner.run_external_gate("build", "build.sh", [], self.root)
        self.assertEqual(status, "ok", "ok means the checker completed, not that the build passed")
        self.assertEqual(runner.gate_exit_code(findings, {"build": status}), 1)
        self.assertIn("assertions failed", findings[0].message)

    def test_optional_skip_is_visible_and_required_skip_fails(self):
        with patch.object(runner, "run_ast_grep", return_value=([], "skipped")):
            findings, statuses = runner.run_gates("files", ["App.java"], self.root)
            self.assertEqual(runner.gate_exit_code(findings, statuses), 2)
            self.config.write_text('[gates.ast-grep]\nrequired=false\n')
            findings, statuses = runner.run_gates("files", ["App.java"], self.root)
            self.assertEqual(runner.gate_exit_code(findings, statuses), 0)
            self.assertEqual(runner.gate_result(findings, statuses), "incomplete")

    def test_excludes_are_consistent_for_hook_and_cli_and_root_build(self):
        config = {"exclude": {"paths": ["src/generated/**", "**/build/**"]}}
        relative = ["src/generated/A.java", "build/B.java", "src/Keep.java"]
        self.assertEqual(runner.filter_excluded_files(relative, config, self.root), ["src/Keep.java"])
        absolute = [str(self.root / p) for p in relative]
        self.assertEqual(runner.filter_excluded_files(absolute, config, self.root), [absolute[-1]])


class TestGateSessionState(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.env = patch.dict(os.environ, CORE_AI_HARNESS_STATE_DIR=str(self.root / "state"))
        self.env.start()
        self.addCleanup(self.env.stop)

    def update(self, file="Bad.java", findings=None, statuses=None, root=None):
        update_gate_state("test", root or self.root, [file], findings or [], statuses or {"ast-grep": "ok"}, {})

    def bad(self, file="Bad.java", gate="ast-grep"):
        return Finding("test-rule", gate, file, 1, severity="ERROR", message="bad")

    def test_unrelated_clean_file_and_other_project_cannot_clear_errors(self):
        self.update(findings=[self.bad()])
        self.update("Clean.java")
        self.update(root=self.root / "another-project")
        self.assertEqual(read_gate_state("test")["pending_errors"], 1)
        self.update()
        self.assertEqual(read_gate_state("test")["pending_errors"], 0)

    def test_failed_or_skipped_rescan_does_not_clear_previous_errors(self):
        self.update(findings=[self.bad()])
        for status in ("error", "skipped", "not_run"):
            self.update(statuses={"ast-grep": status})
            state = read_gate_state("test")
            self.assertEqual(state["pending_errors"], 1)
        self.assertEqual(state["incomplete_checks"], 1)
        self.update()
        self.assertEqual(read_gate_state("test")["incomplete_checks"], 0)

    def test_light_checks_do_not_clear_deep_gate_violations(self):
        self.update(findings=[self.bad(gate="lint")], statuses={"lint": "ok"})
        self.update()
        self.assertEqual(read_gate_state("test")["pending_errors"], 1)

    def test_concurrent_file_updates_keep_all_errors(self):
        def update(index):
            file = f"File{index}.java"
            self.update(file, [self.bad(file)])
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(update, range(20)))
        self.assertEqual(read_gate_state("test")["pending_errors"], 20)

    def test_cli_rescan_can_clear_same_session_after_hook_error(self):
        file = self.root / "Bad.java"
        file.write_text("class Bad {}")
        self.update(findings=[self.bad()])
        result = subprocess.run(
            [sys.executable, str(ROOT / "hooks/_lib/gate_runner.py"), "--scope", "files",
             "--files", str(file), "--project-root", str(self.root), "--session-id", "test", "--json"],
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(read_gate_state("test")["pending_errors"], 0)

    def test_stop_surfaces_unresolved_and_respects_loop_guard(self):
        self.update(findings=[self.bad()])
        with patch("sys.stdin", io.StringIO('{"session_id":"test"}')), patch("sys.stdout", new_callable=io.StringIO) as out:
            with self.assertRaises(SystemExit):
                stop_report.main()
        self.assertEqual(json.loads(out.getvalue())["decision"], "block")
        with patch("sys.stdin", io.StringIO('{"session_id":"test","stop_hook_active":true}')), patch("sys.stdout", new_callable=io.StringIO) as out:
            with self.assertRaises(SystemExit):
                stop_report.main()
        self.assertEqual(out.getvalue(), "")

    def test_post_edit_uses_hook_cwd_and_only_quick_gates(self):
        file = self.root / "Bad.java"
        file.write_text("class Bad {}")
        payload = json.dumps({"session_id": "test", "cwd": str(self.root), "tool_input": {"file_path": "Bad.java"}})
        failure = runner._execution_failure("ast-grep", "scanner unavailable")
        with patch("sys.stdin", io.StringIO(payload)), patch("sys.stdout", new_callable=io.StringIO) as out:
            with patch.object(post_edit_gate, "run_gates", return_value=([failure], {"ast-grep": "error"})) as run:
                post_edit_gate.main()
        self.assertEqual(run.call_args.kwargs["project_root"], self.root)
        self.assertEqual(run.call_args.kwargs["gate_names"], ["ast-grep", "security"])
        self.assertIn("incomplete", json.loads(out.getvalue())["reason"])

    def test_excluded_java_file_does_not_prompt_for_repairs(self):
        (self.root / "Excluded.java").write_text("class Excluded {}")
        payload = json.dumps({"cwd": str(self.root), "tool_input": {"file_path": "Excluded.java"}})
        with patch("sys.stdin", io.StringIO(payload)), patch("sys.stdout", new_callable=io.StringIO) as out:
            with patch.object(post_edit_gate, "run_gates", return_value=([], {"ast-grep": "not_run", "security": "not_run"})):
                post_edit_gate.main()
        self.assertEqual(out.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
