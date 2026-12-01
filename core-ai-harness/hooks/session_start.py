#!/usr/bin/env python3
"""
SessionStart hook - provides project context to Claude at session start.

Reads project configuration and provides a summary of:
- Project type and build tool
- Active profile (default vs fbr)
- Enabled gates and rules
- Quick start instructions

This helps Claude understand the project context and coding standards
before starting work.
"""

import sys
import os
import json
from pathlib import Path

# Add parent directory to Python path so we can import _lib
sys.path.insert(0, str(Path(__file__).parent))

from _lib import PLUGIN_ROOT
from _lib.gate_runner import get_active_profile, get_enabled_gates, load_config
from _lib.project_detector import detect_project
from _lib.rule_loader import get_rules_summary, load_rules_metadata


def main():
    """Entry point for SessionStart hook."""
    try:
        hook_input = json.loads(sys.stdin.read())
    except (ValueError, EOFError):
        hook_input = {}
    cwd = Path(hook_input.get("cwd") or Path.cwd()).resolve()

    # Detect project type
    project_info = detect_project(cwd)

    # Load configuration
    try:
        config = load_config(project_root=cwd)
    except ValueError as exc:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": f"Gate configuration invalid; checks incomplete: {exc}. Fix configuration before claiming passed.",
        }}))
        sys.exit(0)

    # Get active profile (from [profile].active in config.toml)
    profile = get_active_profile(config)

    # Get enabled gates for this profile
    enabled_gates = get_enabled_gates(config, profile)

    # Build context message
    context_parts = [
        "## Project Context",
        "",
        f"**Project Type:** {project_info.type}",
        f"**Build Tool:** {project_info.build_tool}",
        f"**Active Profile:** {profile}",
        f"**Gate session_id:** {hook_input.get('session_id', 'unknown')}",
        "Pass this ID as --session-id when manually rerunning gates to sync this session's reminders.",
        "",
        "### Enabled Gates",
    ]

    if enabled_gates:
        for gate in enabled_gates:
            context_parts.append(f"- ✅ {gate}")
    else:
        context_parts.append("- ⚠️ No gates enabled for this profile")

    # Add rules summary
    rules = load_rules_metadata()
    context_parts.extend([
        "",
        "### Coding Standards",
        "",
        get_rules_summary(rules),
        "",
        f"Read before design/implementation/review: {PLUGIN_ROOT / 'rules' / 'implementation-discipline.md'}",
        f"For FBR/core-ng projects only, also read: {PLUGIN_ROOT / 'rules' / 'fbr-java-boundaries.md'}",
        "",
        "### Quick Start",
        "",
        "- Run `/gates` to manually check your code",
        "- Run `/gate-fixer` to automatically fix gate violations",
        "- PostToolUse hook automatically checks Java files after editing",
        "",
        "### Cross-model Review Workflow",
        "",
        "- `/core-ai-harness:develop`: design -> review/revise -> human design approval -> implement/test -> code review/fix -> human code approval",
        "- `/core-ai-harness:design-review` and `/core-ai-harness:code-review`: standalone review; modify only when authorized",
        "- Design and code each allow at most 3 reviews total (initial + up to 2 re-reviews); resume saved counters, never reset on fixes or fallback",
        "- Prefer Codex CLI / gpt-6.1-sol; access failure uses the native review-fallback agent with the configured default model, then stays on fallback for that stage",
        "- Persist reports, input revisions and findings; model readiness is not human approval; disclose fallback/same-model review",
        f"- Read the shared protocol before starting: {PLUGIN_ROOT / 'references' / 'cross-review.md'}",
    ])

    # Output as JSON with additionalContext for Claude Code hook system
    output = {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": "\n".join(context_parts),
        }
    }
    print(json.dumps(output))

    # Exit successfully (0 = no block)
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        # Catch-all: never let the hook fail with an error
        # This prevents "hook error" messages from appearing
        # Log to stderr for debugging
        print(f"SessionStart hook error: {e}", file=sys.stderr)
        sys.exit(0)

