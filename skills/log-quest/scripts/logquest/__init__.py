"""
LogQuest - deterministic helpers for the log-quest root-cause skill.

Everything in this package is stdlib-only, has no network access and never
touches credentials. The scripts produce structured facts and validation
reports; they never produce conclusions.

See docs/contract-freeze.md for why the contract is pinned to the running
server code rather than the design document.
"""

from __future__ import annotations

from pathlib import Path

# Package directory: skills/log-quest/scripts/logquest/
PACKAGE_DIR = Path(__file__).resolve().parent

# Scripts directory: skills/log-quest/scripts/
SCRIPTS_DIR = PACKAGE_DIR.parent

# Skill directory: skills/log-quest/
SKILL_DIR = SCRIPTS_DIR.parent

# Templates / references / examples
TEMPLATES_DIR = SKILL_DIR / "templates"
REFERENCES_DIR = SKILL_DIR / "references"
EXAMPLES_DIR = SKILL_DIR / "examples"
