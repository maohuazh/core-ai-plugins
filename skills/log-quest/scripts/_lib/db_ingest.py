"""
解析数据库查询响应并登记证据。

从查询服务接收响应后：
1. 归一化状态到契约词汇表
2. 在 run_dir 中登记证据
3. 如果状态是失败的，记录到限制章节
"""
from pathlib import Path
from datetime import datetime
from typing import Any
from .run_dir import RunDir
from .contract import normalize_query_status
from .clock import now_utc


def ingest_response(
    run_dir: RunDir,
    response: dict[str, Any],
    hypothesis_id: str | None = None,
    timestamp: datetime | None = None,
) -> dict[str, Any]:
    """
    解析查询响应并登记证据。

    Args:
        run_dir: run 目录
        response: 查询服务的响应
        hypothesis_id: 关联的假设 ID（可选）
        timestamp: 查询时间戳（可选，默认为当前时间）

    Returns:
        归一化后的证据记录
    """
    if timestamp is None:
        timestamp = now_utc()

    # 归一化状态
    raw_status = response.get("status", "unknown")
    normalized_status, warning = normalize_query_status(raw_status)

    # 提取证据信息
    server_evidence_id = response.get("evidence_id")
    rows = response.get("rows", [])
    row_count = response.get("row_count", len(rows))
    warnings = response.get("warnings", [])
    error = response.get("error")

    # 如果状态是警告级别，添加到警告列表
    if warning:
        warnings.append(warning)

    # 确定证据类型
    query_type = response.get("query_type", "sql")
    if query_type == "sql":
        kind = "sql"
    elif query_type in ("mongo_find", "mongo_aggregate"):
        kind = "mongo"
    else:
        # 如果无法确定，默认使用 sql
        kind = "sql"

    # 登记证据
    evidence_id, created = run_dir.allocate_evidence(
        kind=kind,
        source=f"db:{raw_status}",
        document_id=server_evidence_id,
        status=normalized_status,
        observed_at=timestamp.isoformat(),
        datasource_id=response.get("datasource_id"),
        datasource_role=response.get("datasource_role"),
        note=hypothesis_id,
    )

    # 获取完整的证据条目
    evidence = run_dir.evidence_entry(evidence_id)

    # 记录查询详情到 derived
    query_record = {
        "evidence_id": evidence_id,
        "server_evidence_id": server_evidence_id,
        "hypothesis_id": hypothesis_id,
        "status": normalized_status,
        "raw_status": raw_status,
        "rows": rows,
        "row_count": row_count,
        "warnings": warnings,
        "error": error,
        "queried_at": timestamp.isoformat(),
    }

    run_dir.write_derived(f"db-{evidence_id}.json", query_record)

    # 如果状态是失败的，记录到限制章节
    if normalized_status in ("denied", "timeout", "unavailable"):
        limitation = {
            "type": "db_query_failed",
            "evidence_id": evidence_id,
            "status": normalized_status,
            "hypothesis_id": hypothesis_id,
            "error": error,
        }
        run_dir.add_limitation(limitation)

    return evidence


def ingest_multiple(
    run_dir: RunDir,
    responses: list[dict[str, Any]],
    hypothesis_id: str | None = None,
    timestamp: datetime | None = None,
) -> list[dict[str, Any]]:
    """
    解析多个查询响应并登记证据。

    Args:
        run_dir: run 目录
        responses: 查询服务的响应列表
        hypothesis_id: 关联的假设 ID（可选，应用于所有响应）
        timestamp: 查询时间戳（可选，默认为当前时间）

    Returns:
        归一化后的证据记录列表
    """
    evidences = []
    for response in responses:
        evidence = ingest_response(run_dir, response, hypothesis_id, timestamp)
        evidences.append(evidence)
    return evidences


def summarize_db_results(run_dir: RunDir) -> dict[str, Any]:
    """
    汇总数据库查询结果。

    Args:
        run_dir: run 目录

    Returns:
        汇总统计
    """
    # 查找所有数据库相关的证据（sql 和 mongo）
    db_evidences = [
        evidence
        for evidence in run_dir.state.get("evidence", {}).values()
        if evidence.get("kind") in ("sql", "mongo")
    ]

    if not db_evidences:
        return {
            "total": 0,
            "by_status": {},
            "total_rows": 0,
        }

    # 按状态分组
    by_status: dict[str, int] = {}
    total_rows = 0

    for evidence in db_evidences:
        status = evidence.get("status", "unknown")
        by_status[status] = by_status.get(status, 0) + 1

        # 读取对应的 derived 文件获取行数
        evidence_id = evidence.get("evidence_id")
        if evidence_id:
            try:
                query_record = run_dir.read_derived(f"db-{evidence_id}.json")
                total_rows += query_record.get("row_count", 0)
            except Exception:
                pass

    return {
        "total": len(db_evidences),
        "by_status": by_status,
        "total_rows": total_rows,
    }
