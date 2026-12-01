"""
Verb: locate (阶段 A)

根据日志 ID 定位单条日志记录。
"""

from __future__ import annotations

import argparse

from .. import envelope
from .. import run_dir, contract
from ..es_query import ESQueryBuilder
from ..es_response import normalize_es_response


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    """Add locate verb parser."""
    parser = subparsers.add_parser(
        "locate",
        help="定位单条日志记录（阶段 A）",
        description="根据日志 ID 在 Elasticsearch 中定位单条日志记录。",
    )
    parser.add_argument(
        "log_id",
        help="日志 ID（action 或 trace 索引的 _id）",
    )
    parser.add_argument(
        "--index",
        default="action-*",
        help="ES 索引模式（默认: action-*）",
    )
    parser.add_argument(
        "--curl-cmd",
        action="store_true",
        help="输出 curl 命令而非执行",
    )
    parser.set_defaults(func=run)


def run(args: argparse.Namespace) -> envelope.Envelope:
    """Execute locate verb."""
    # 创建查询构造器并构建查询
    builder = ESQueryBuilder()
    query = builder.build_locate_query(args.index, args.log_id)

    # 生成 curl 命令
    curl_cmd = _build_curl_command(query, args.index)

    if args.curl_cmd:
        return envelope.Envelope(
            ok=True,
            data={"curl_command": curl_cmd},
        )

    # 实际执行查询（这里只是生成命令，实际执行由用户完成）
    return envelope.Envelope(
        ok=True,
        data={
            "curl_command": curl_cmd,
            "instruction": "请执行上述 curl 命令，然后将响应保存到文件并使用 ingest 命令解析",
        },
    )


def _build_curl_command(query: dict, index: str) -> str:
    """Build curl command for ES query."""
    import json

    query_json = json.dumps(query, indent=2, ensure_ascii=False)
    return f"""curl -X POST "${{ES_HOST}}/{index}/_search" \\
  -H "Content-Type: application/json" \\
  -d '{query_json}'"""
