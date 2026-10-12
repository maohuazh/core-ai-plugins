"""
The router behind ``scripts/logquest.py``.

Kept deliberately thin: it parses arguments, finds the verb's handler and hands
it to the guarded runner. Every path out of here - including a bad argument -
produces a JSON envelope on stdout, so a caller never has to distinguish
"the command failed" from "the command printed something odd".
"""

from __future__ import annotations

import argparse
import sys

from . import envelope
from .verbs import VERB_MODULES


class LQArgumentParser(argparse.ArgumentParser):
    """argparse that fails as an envelope instead of as usage text on stderr."""

    def error(self, message: str):  # type: ignore[override]
        raise envelope.VerbError(
            "INPUT_INVALID", f"{message}\n\n{self.format_usage()}"
        )


def verb_names() -> list[str]:
    """Registered verb names, in --help order."""
    return [module.__name__.rsplit(".", 1)[-1] for module in VERB_MODULES]


def build_parser() -> LQArgumentParser:
    parser = LQArgumentParser(
        prog="logquest.py",
        description=(
            "LogQuest 日志根因分析——确定性辅助脚本。\n"
            "\n"
            "每个 verb 都向 stdout 输出单个 JSON 信封（ok / data / warnings / "
            "evidence / next / error），并用退出码表达结果类别：\n"
            "  0 完成   1 有警告/部分结果   2 前置条件缺失   3 策略拒绝   "
            "4 输入无效   5 内部错误\n"
            "\n"
            "脚本只产出结构化事实与校验报告，不产出根因结论——"
            "分类与置信度由分析者判断。"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--debug", action="store_true",
        help="失败时保留调试细节（traceback 始终只写 stderr，不污染 stdout）",
    )
    subparsers = parser.add_subparsers(dest="verb", metavar="<verb>")
    for module in VERB_MODULES:
        module.add_parser(subparsers)
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()

    try:
        args = parser.parse_args(argv)
    except envelope.VerbError as exc:
        return envelope.emit(envelope.make_error("cli", exc.code, exc.message))

    handler = getattr(args, "handler", None)
    if handler is None:
        names = verb_names()
        return envelope.emit(envelope.make_error(
            "cli", "INPUT_INVALID",
            f"未指定 verb；可用：{', '.join(names)}",
            details={"verbs": names},
        ))

    return envelope.run_guarded(
        args.verb, lambda: handler(args), debug=getattr(args, "debug", False)
    )
