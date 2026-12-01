"""Native plugin wiring and CLI contract tests, without model/API calls."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hooks"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gates"))
from _lib.rule_loader import _parse_frontmatter
from install import copy_rules

ROOT = Path(__file__).resolve().parents[1]


class TestNativeReviewWiring(unittest.TestCase):
    def test_session_start_context_uses_native_envelope(self):
        with tempfile.TemporaryDirectory() as temp:
            result = subprocess.run(
                [sys.executable, str(ROOT / "hooks/session_start.py")],
                cwd=temp, input='{"session_id":"review-test"}', text=True,
                capture_output=True, timeout=10, check=True,
            )
        value = json.loads(result.stdout)
        output = value["hookSpecificOutput"]
        self.assertEqual(output["hookEventName"], "SessionStart")
        context = output["additionalContext"]
        self.assertIn(str(ROOT / "references/cross-review.md"), context)
        self.assertNotIn("decision", value)

    def test_registered_hooks_execute_from_plugin_path_with_spaces(self):
        hooks = json.loads((ROOT / "hooks/hooks.json").read_text())["hooks"]
        with tempfile.TemporaryDirectory() as temp:
            plugin_path = Path(temp) / "plugin with spaces"
            plugin_path.symlink_to(ROOT, target_is_directory=True)
            env = dict(os.environ, CLAUDE_PLUGIN_ROOT=str(plugin_path))
            for event, matchers in hooks.items():
                for matcher in matchers:
                    for hook in matcher["hooks"]:
                        with self.subTest(event=event):
                            result = subprocess.run(
                                hook["command"], shell=True, cwd=temp, env=env,
                                input='{"session_id":"path-test","stop_hook_active":true}',
                                text=True, capture_output=True, timeout=10,
                            )
                            self.assertEqual(result.returncode, 0, result.stderr)
                            if event == "SessionStart":
                                self.assertIn("hookSpecificOutput", json.loads(result.stdout))

    def test_gate_install_delivers_review_rule(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp)
            copy_rules(project)
            installed = project / ".claude/rules/core-ai-harness/review-workflow.md"
            self.assertEqual(installed.read_bytes(), (ROOT / "rules/review-workflow.md").read_bytes())

    def test_fallback_preserves_default_model_and_read_only_tools(self):
        meta = _parse_frontmatter((ROOT / "agents/review-fallback.md").read_text())
        self.assertEqual(meta["name"], "review-fallback")
        self.assertNotIn("model", meta)
        tools = {item.strip() for item in meta["tools"].split(",")}
        self.assertTrue(tools)
        self.assertLessEqual(tools, {"Read", "Glob", "Grep", "LSP"})

    def test_review_skill_references_resolve_inside_plugin(self):
        for name in ("develop", "design-review", "code-review"):
            path = ROOT / "skills" / name / "SKILL.md"
            for ref in re.findall(r"\]\(([^)]+)\)", path.read_text()):
                resolved = (path.parent / ref).resolve()
                with self.subTest(skill=name, ref=ref):
                    self.assertTrue(resolved.is_relative_to(ROOT))
                    self.assertTrue(resolved.is_file(), resolved)

    def test_marketplace_and_plugin_versions_match(self):
        version = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())["version"]
        for manifest in (ROOT / ".claude-plugin/marketplace.json",
                         ROOT.parent / ".claude-plugin/marketplace.json"):
            entries = json.loads(manifest.read_text())["plugins"]
            entry = next(item for item in entries if item["name"] == "core-ai-harness")
            self.assertEqual(entry["version"], version)

    def test_documented_codex_command_passes_paths_and_input_literally(self):
        # Execute the actual documented shell block against an argv-capturing fake CLI.
        # This validates quoting and flags, not any model's review decisions.
        document = (ROOT / "references/cross-review.md").read_text()
        command = re.search(r"```bash\n(codex exec .*?)\n```", document, re.S).group(1)
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            review = base / "review with spaces"
            review.mkdir()
            prompt = "原始需求：保留业务约束；审查第 2 版。\n"
            (review / "input-r2.md").write_text(prompt)
            capture = base / "capture.json"
            binary = base / "codex"
            binary.write_text(
                f"#!{sys.executable}\n"
                "import json,os,sys\n"
                "from pathlib import Path\n"
                "Path(os.environ['CAPTURE']).write_text(json.dumps({'argv':sys.argv[1:], 'input':sys.stdin.read()}))\n"
            )
            binary.chmod(0o755)
            env = dict(os.environ, PATH=str(base) + os.pathsep + os.environ["PATH"],
                       HARNESS_PLUGIN_ROOT=str(ROOT), HARNESS_REVIEW_DIR=str(review),
                       HARNESS_REVIEW_ROUND="2", CAPTURE=str(capture))
            result = subprocess.run(command, shell=True, env=env, text=True,
                                    capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            value = json.loads(capture.read_text())
        args = value["argv"]
        self.assertEqual(args[0], "exec")
        self.assertEqual(args[args.index("--model") + 1], "gpt-6.1-sol")
        self.assertEqual(args[args.index("--sandbox") + 1], "read-only")
        self.assertEqual(args[args.index("--output-schema") + 1], str(ROOT / "references/review-schema.json"))
        self.assertEqual(args[args.index("--output-last-message") + 1], str(review / "review-r2.json"))
        self.assertIn('model_provider="openai"', args)
        self.assertIn('approval_policy="never"', args)
        self.assertEqual(value["input"], prompt)


if __name__ == "__main__":
    unittest.main()
