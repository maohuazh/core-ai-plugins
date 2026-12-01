#!/usr/bin/env python3
"""PostToolUse: quick source gates; full build/lint run in code-review or /gates."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from _lib import is_java_file
from _lib.gate_runner import gate_result, run_gates


def main():
    try:
        hook_input = json.loads(sys.stdin.read())
    except (json.JSONDecodeError, EOFError):
        return
    root = Path(hook_input.get("cwd") or Path.cwd()).resolve()
    file = hook_input.get("tool_input", {}).get("file_path", "")
    if not file or not is_java_file(file):
        return
    path = root / file
    if not path.is_file():
        return
    findings, statuses = run_gates(
        scope="files", files=[str(path)], project_root=root,
        gate_names=["ast-grep", "security"],
        session_id=hook_input.get("session_id", "unknown"),
    )
    errors = [finding for finding in findings if finding.severity == "ERROR"]
    # An intentionally excluded Java file is not_run, not a scanner failure.
    unavailable = {gate: status for gate, status in statuses.items() if status in ("skipped", "error")}
    if not errors and not unavailable:
        return
    reason = [f"Gate result: {gate_result(findings, statuses)}"]
    reason += [f"- {f.gate} {f.file}:{f.line} {f.rule_id}: {f.message}" for f in errors[:10]]
    if unavailable:
        reason.append(f"Checks not completed: {unavailable}. Skipped is not passed.")
    reason.append("Fix violations and rerun affected checks. Full build/lint remain for code-review or /gates.")
    print(json.dumps({
        "decision": "block", "reason": "\n".join(reason),
        "hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": json.dumps({
                "gate_statuses": statuses, "findings": [f.to_dict() for f in findings],
            }, ensure_ascii=False),
        },
    }, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(json.dumps({"decision": "block", "reason": f"Gate check incomplete: {exc}"}))
