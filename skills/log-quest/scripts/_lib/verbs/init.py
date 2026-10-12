"""``init`` - open an investigation run."""

from __future__ import annotations

import argparse
from pathlib import Path

from .. import clock, contract, envelope, run_dir


def add_parser(subparsers: argparse._SubParsersAction) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "init",
        help="创建一次调查的 run 目录与 state.json",
        description=(
            "创建一个新的调查 run 目录（默认 ./.logquest/<investigation_id>/），"
            "初始化 state.json，并把 run root 的 current 指针指向它。"
        ),
    )
    parser.add_argument(
        "--run-root", default=None,
        help="run 根目录（默认 ./.logquest）",
    )
    parser.add_argument(
        "--investigation-id", default=None,
        help=f"指定调查 ID；默认自动分配 {contract.INVESTIGATION_ID_EXAMPLE} 形态的下一个序号",
    )
    parser.add_argument(
        "--environment", default=None,
        help="环境标识（prod / staging / dev），写入报告范围章节",
    )
    parser.add_argument(
        "--now", default=None,
        help="覆盖当前时间（ISO-8601），用于可复现测试；生产不传",
    )
    parser.set_defaults(verb="init", handler=run)
    return parser


def run(args: argparse.Namespace) -> dict:
    moment = clock.parse_timestamp(args.now) if args.now else clock.now_utc()
    root = Path(args.run_root).expanduser() if args.run_root else run_dir.run_root()

    run_dir_obj = run_dir.RunDir.create(
        root,
        investigation_id=args.investigation_id,
        environment=args.environment,
        moment=moment,
    )

    warnings: list[dict] = []
    if args.environment is None:
        warnings.append(envelope.warning(
            "ENVIRONMENT_UNSET",
            "未指定 --environment；报告的范围章节会缺少环境信息",
        ))

    pending = run_dir_obj.phases_not_completed()
    next_steps = []
    if pending:
        phase, _ = pending[0]
        next_steps.append(envelope.next_step(
            contract.PHASE_SUGGESTED_VERB[phase],
            [],
            f"推进阶段 {phase}",
            required=True,
        ))

    return envelope.make_ok(
        "init",
        run=str(run_dir_obj.path),
        data=run_dir_obj.summary(),
        warnings=warnings,
        next_steps=next_steps,
    )
