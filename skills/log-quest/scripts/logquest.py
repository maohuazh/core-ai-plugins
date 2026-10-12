#!/usr/bin/env python3
"""
LogQuest - the single entry point for the skill's deterministic helpers.

Usage::

    python3 ${CLAUDE_PLUGIN_ROOT}/scripts/logquest.py <verb> [verb-args] [--run DIR]
    python3 ${CLAUDE_PLUGIN_ROOT}/scripts/logquest.py --help
    python3 ${CLAUDE_PLUGIN_ROOT}/scripts/logquest.py <verb> --help

One entry point on purpose: a caller has exactly one command to remember, and
``<verb> --help`` is self-describing. Every verb writes a single JSON envelope
to stdout and reports its outcome through its exit code.

stdlib only, no network, no credentials - the Java query service owns
connecting, policy and audit (see docs/contract-freeze.md, decision D4).
"""

from __future__ import annotations

import sys
from pathlib import Path

# scripts/logquest.py -> scripts/ on the path, so `_lib` imports cleanly
# whether this file is executed directly or driven from a test.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _lib.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
