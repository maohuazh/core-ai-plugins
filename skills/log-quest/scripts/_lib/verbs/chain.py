"""
Verb: chain (阶段 C)

根据 ref_id 追踪上下游调用链。
"""

from __future__ import annotations

import argparse

from .. import envelope
from .. import run_dir, contract
from ..es_query import ESQueryBuilder
from ..es_response import normalize_es_response


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    """Add chain verb parser."""
    parser = subparsers.add_parser(
        "chain",
        help="追踪调用链（阶段 C）",
        description="根据 ref_id 追踪上下游调用链。",
    )
    parser.add_argument(
        "ref_id",
        help="引用 ID（上游请求的 id）",
    )
    parser.add_argument(
        "--index",
        default="action-*",
        help="ES 索引模式（默认: action-*）",
    )
    parser.add_argument(
        "--from-time",
        help="起始时间（ISO 格式）",
    )
    parser.add_argument(
        "--to-time",
        help="结束时间（ISO 格式）",
    )
    parser.add_argument(
        "--curl-cmd",
        action="store_true",
        help="输出 curl 命令而非执行",
    )
    parser.set_defaults(func=run)


def run(args: argparse.Namespace) -> envelope.Envelope:
    """Execute chain verb."""
    # 构建时间范围
    time_range = None
    if args.from_time or args.to_time:
        time_range = {
            "gte": args.from_time or "now-1h",
            "lte": args.to_time or "now",
        }

    # 创建查询构造器并构建查询
    builder = ESQueryBuilder()
    query = builder.build_chain_query(args.index, args.ref_id, time_range)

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
