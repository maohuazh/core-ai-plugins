"""``status`` - report where an investigation stands.

This is the verb that replaces the model's own bookkeeping: phase status,
evidence counts and accumulated warnings all come from run state rather than
from the transcript.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from .. import contract, envelope, run_dir


def add_parser(subparsers: argparse._SubParsersAction) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "status",
        help="查看当前调查的进度（阶段状态、证据计数、累积警告）",
        description=(
            "读取 run 的 state.json 并汇报进度。未指定 --run 时使用 run root 的 "
            "current 指针。"
        ),
    )
    parser.add_argument("--run", default=None,
                        help="run 目录；默认取 ./.logquest/current")
    parser.add_argument("--run-root", default=None,
                        help="run 根目录（默认 ./.logquest），仅在未指定 --run 时使用")
    parser.set_defaults(verb="status", handler=run)
    return parser


def run(args: argparse.Namespace) -> dict:
    root = Path(args.run_root).expanduser() if args.run_root else None
    path = run_dir.resolve_run(args.run, root)
    investigation = run_dir.RunDir.load(path)

    summary = investigation.summary(include_phase_detail=True)

    # `next` is derived from the phases actually pending, not from a canned
    # script - a hint that does not match the data is worse than no hint.
    next_steps = [
        envelope.next_step(
            contract.PHASE_SUGGESTED_VERB[phase],
            [],
            f"阶段 {phase} 当前为 {status}",
            required=status != "not_started",
        )
        for phase, status in investigation.phases_not_completed()[:3]
    ]

    return envelope.make_ok(
        "status",
        run=str(investigation.path),
        data=summary,
        warnings=list(investigation.state["warnings"]),
        evidence=investigation.evidence_ids(),
        next_steps=next_steps,
    )
