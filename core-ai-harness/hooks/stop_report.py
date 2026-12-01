#!/usr/bin/env python3
"""
Stop hook - lightweight session-end reminder.

IMPORTANT: Stop fires at the END OF EVERY TURN, not at session end.
This hook checks for unresolved gate violations and reminds Claude.

It performs a LIGHTWEIGHT check only:
- Checks whether this session has unresolved gate ERROR findings
- Returns a decision:block with a short reason to remind Claude
- MUST check `stop_hook_active` input to avoid infinite loops
  (system blocks after 8 consecutive Stop blocks per turn)

For full session reports, use SessionEnd instead.
"""

import json
import sys
from pathlib import Path

# Add parent directory to Python path so we can import _lib
sys.path.insert(0, str(Path(__file__).parent))
from _lib.session_state import read_gate_state


def main():
    """Entry point for Stop hook (lightweight version)."""
    # Read hook input
    try:
        hook_input = json.loads(sys.stdin.read())
    except (json.JSONDecodeError, EOFError):
        sys.exit(0)

    # CRITICAL: check stop_hook_active to prevent infinite loops
    # 首次 Stop (stop_hook_active=False) → 应该检查并提醒
    # 续跑状态 (stop_hook_active=True) → 直接退出，避免死循环
    if hook_input.get("stop_hook_active", False):
        # Claude Code is in a stop-hook loop guard; do nothing
        sys.exit(0)

    # Lightweight check: look for the session gate state file
    # (written by post_edit_gate.py after every Java edit)
    session_id = hook_input.get("session_id", "unknown")

    try:
        state = read_gate_state(session_id)
        pending_errors = state.get("pending_errors", 0)
        incomplete = state.get("incomplete_checks", 0)
        if pending_errors or incomplete:
            print(json.dumps({
                "decision": "block",
                "reason": (
                    f"{pending_errors} unresolved gate violation(s), {incomplete} incomplete check(s). "
                    "Fix and rescan affected files using /gates or /gate-check with "
                    f"--session-id {session_id}; unrelated clean files cannot clear these results."
                ),
            }))
    except (OSError, ValueError) as exc:
        print(json.dumps({"decision": "block", "reason": f"Gate state unreadable: {exc}; rescan before claiming passed."}))

    # No pending issues, allow stop
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Never let the hook fail
        sys.exit(0)
