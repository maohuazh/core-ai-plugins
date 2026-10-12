#!/usr/bin/env python3
"""
Stop hook for log-quest skill.

Reminds the user to run the review step when a log analysis session is ending.
This is a soft reminder hook - it doesn't block the session from ending.
"""

import json
import os
import sys
from pathlib import Path

# Add scripts directory to path
scripts_dir = Path(__file__).parent.parent / "scripts"
sys.path.insert(0, str(scripts_dir))

from _lib.run_dir import resolve_run, run_root


def check_pending_review() -> bool:
    """
    Check if there's an active investigation with pending review.

    Returns:
        True if review is pending, False otherwise
    """
    try:
        # Try to find current run
        root = run_root()
        if not root.exists():
            return False

        run = resolve_run(None, root)
        if not run:
            return False

        # Load run state
        state_file = run / "state.json"
        if not state_file.exists():
            return False

        with open(state_file, "r") as f:
            state = json.load(f)

        # Check if review step (step 6) has been completed
        review_completed = state.get("review_completed", False)
        report_generated = state.get("report_generated", False)

        # If report is generated but review not completed, remind user
        return report_generated and not review_completed

    except Exception:
        # If anything goes wrong, don't block the session
        return False


def main():
    """Main entry point for the stop hook."""
    try:
        # Read hook input from stdin
        hook_input = json.load(sys.stdin)

        # Check if we should remind the user
        if check_pending_review():
            # Output a reminder message
            reminder = {
                "type": "reminder",
                "message": "💡 Log analysis report generated. Consider running 'python3 scripts/logquest.py review' to validate findings before sharing."
            }
            print(json.dumps(reminder))

        # Always exit with 0 to not block the session
        sys.exit(0)

    except Exception as e:
        # Never block the session due to hook errors
        sys.exit(0)


if __name__ == "__main__":
    main()
