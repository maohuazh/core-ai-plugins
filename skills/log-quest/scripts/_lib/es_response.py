"""
Elasticsearch 响应归一化模块。

将 ES 响应转换为标准化的证据格式，便于后续处理。
"""

from typing import Any, Dict, List, Optional
from datetime import datetime


def normalize_es_response(
    response: Dict[str, Any],
    index_pattern: str,
    query_type: str
) -> Dict[str, Any]:
    """
    将 ES 响应归一化为标准化的证据格式。

    Args:
        response: ES 原始响应
        index_pattern: 查询的索引模式
        query_type: 查询类型（locate/flow/chain/keys/trace）

    Returns:
        归一化后的证据字典
    """
    # 提取基本信息
    took = response.get("took", 0)
    timed_out = response.get("timed_out", False)
    shards = response.get("_shards", {})

    # 提取命中信息
    hits_data = response.get("hits", {})
    total = hits_data.get("total", {})
    if isinstance(total, dict):
        total_count = total.get("value", 0)
        total_relation = total.get("relation", "eq")
    else:
        # ES 7.x 之前版本的格式
        total_count = total
        total_relation = "eq"

    hits = hits_data.get("hits", [])

    # 构建归一化结果
    normalized = {
        "type": "elasticsearch",
        "index_pattern": index_pattern,
        "query_type": query_type,
        "took_ms": took,
        "timed_out": timed_out,
        "shards": {
            "total": shards.get("total", 0),
            "successful": shards.get("successful", 0),
            "skipped": shards.get("skipped", 0),
            "failed": shards.get("failed", 0)
        },
        "total_hits": total_count,
        "total_relation": total_relation,
        "returned_count": len(hits),
        "documents": []
    }

    # 归一化每个文档
    for hit in hits:
        doc = normalize_hit(hit, index_pattern)
        normalized["documents"].append(doc)

    return normalized


def normalize_hit(hit: Dict[str, Any], index_pattern: str) -> Dict[str, Any]:
    """
    将单个 ES hit 归一化为标准格式。

    Args:
        hit: ES hit 对象
        index_pattern: 索引模式

    Returns:
        归一化后的文档字典
    """
    source = hit.get("_source", {})

    # 提取核心字段
    doc_id = hit.get("_id", "")
    index = hit.get("_index", "")
    score = hit.get("_score")

    # 提取时间戳
    timestamp = source.get("@timestamp", "")
    if timestamp:
        try:
            # 尝试解析 ISO 格式
            if isinstance(timestamp, str):
                # 保持原始格式
                pass
        except Exception:
            pass

    # 构建归一化文档
    normalized_doc = {
        "id": doc_id,
        "index": index,
        "score": score,
        "timestamp": timestamp,
        "source": source
    }

    # 提取高亮（如果有）
    highlight = hit.get("highlight")
    if highlight:
        normalized_doc["highlight"] = highlight

    # 提取排序值（如果有）
    sort = hit.get("sort")
    if sort:
        normalized_doc["sort"] = sort

    return normalized_doc


def extract_correlation_ids(normalized_response: Dict[str, Any]) -> List[str]:
    """
    从归一化的响应中提取所有 correlation_id。

    Args:
        normalized_response: 归一化后的响应

    Returns:
        correlation_id 列表
    """
    correlation_ids = set()

    for doc in normalized_response.get("documents", []):
        source = doc.get("source", {})
        correlation_id = source.get("correlation_id")
        if correlation_id:
            # correlation_id 可能是字符串或数组
            if isinstance(correlation_id, list):
                correlation_ids.update(correlation_id)
            else:
                correlation_ids.add(correlation_id)

    return list(correlation_ids)


def extract_ref_ids(normalized_response: Dict[str, Any]) -> List[str]:
    """
    从归一化的响应中提取所有 ref_id。

    Args:
        normalized_response: 归一化后的响应

    Returns:
        ref_id 列表
    """
    ref_ids = set()

    for doc in normalized_response.get("documents", []):
        source = doc.get("source", {})
        ref_id = source.get("ref_id")
        if ref_id:
            # ref_id 可能是字符串或数组
            if isinstance(ref_id, list):
                ref_ids.update(ref_id)
            else:
                ref_ids.add(ref_id)

    return list(ref_ids)


def extract_document_ids(normalized_response: Dict[str, Any]) -> List[str]:
    """
    从归一化的响应中提取所有文档 ID。

    Args:
        normalized_response: 归一化后的响应

    Returns:
        文档 ID 列表
    """
    return [doc.get("id", "") for doc in normalized_response.get("documents", [])]


def extract_error_codes(normalized_response: Dict[str, Any]) -> List[str]:
    """
    从归一化的响应中提取所有 error_code。

    Args:
        normalized_response: 归一化后的响应

    Returns:
        error_code 列表
    """
    error_codes = set()

    for doc in normalized_response.get("documents", []):
        source = doc.get("source", {})
        error_code = source.get("error_code")
        if error_code:
            error_codes.add(error_code)

    return list(error_codes)


def extract_business_keys(
    normalized_response: Dict[str, Any],
    key_name: str
) -> List[str]:
    """
    从归一化的响应中提取指定业务键的所有值。

    Args:
        normalized_response: 归一化后的响应
        key_name: 业务键名称（如 "merchant_id"）

    Returns:
        业务键值列表
    """
    values = set()

    for doc in normalized_response.get("documents", []):
        source = doc.get("source", {})
        context = source.get("context", {})
        value = context.get(key_name)
        if value:
            # 业务键值可能是字符串或数组
            if isinstance(value, list):
                values.update(value)
            else:
                values.add(value)

    return list(values)


def build_timeline(normalized_response: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    从归一化的响应构建时间线。

    Args:
        normalized_response: 归一化后的响应

    Returns:
        时间线条目列表，按时间戳排序
    """
    timeline = []

    for doc in normalized_response.get("documents", []):
        source = doc.get("source", {})
        timestamp = source.get("@timestamp", "")

        if not timestamp:
            continue

        entry = {
            "timestamp": timestamp,
            "id": doc.get("id", ""),
            "service": source.get("app", ""),
            "action": source.get("action", ""),
            "result": source.get("result", ""),
            "error_code": source.get("error_code"),
            "correlation_id": source.get("correlation_id"),
            "ref_id": source.get("ref_id")
        }

        timeline.append(entry)

    # 按时间戳排序
    timeline.sort(key=lambda x: x["timestamp"])

    return timeline


def check_response_health(normalized_response: Dict[str, Any]) -> Dict[str, Any]:
    """
    检查响应的健康状态。

    Args:
        normalized_response: 归一化后的响应

    Returns:
        健康状态报告
    """
    shards = normalized_response.get("shards", {})
    timed_out = normalized_response.get("timed_out", False)
    total_hits = normalized_response.get("total_hits", 0)
    returned_count = normalized_response.get("returned_count", 0)
    total_relation = normalized_response.get("total_relation", "eq")

    # 检查分片状态
    shards_failed = shards.get("failed", 0)
    shards_total = shards.get("total", 0)
    shards_healthy = shards_failed == 0

    # 检查是否截断
    truncated = False
    if total_relation == "gte":
        truncated = True
    elif returned_count < total_hits:
        truncated = True

    # 构建健康报告
    health = {
        "healthy": shards_healthy and not timed_out,
        "shards_healthy": shards_healthy,
        "timed_out": timed_out,
        "truncated": truncated,
        "shards": {
            "total": shards_total,
            "successful": shards.get("successful", 0),
            "failed": shards_failed,
            "skipped": shards.get("skipped", 0)
        },
        "hits": {
            "total": total_hits,
            "returned": returned_count,
            "relation": total_relation
        },
        "warnings": []
    }

    # 添加警告
    if not shards_healthy:
        health["warnings"].append(
            f"{shards_failed} shard(s) failed"
        )

    if timed_out:
        health["warnings"].append("Query timed out")

    if truncated:
        health["warnings"].append(
            f"Results truncated: returned {returned_count} of {total_hits} hits"
        )

    return health


def summarize_response(normalized_response: Dict[str, Any]) -> Dict[str, Any]:
    """
    生成响应的摘要信息。

    Args:
        normalized_response: 归一化后的响应

    Returns:
        摘要字典
    """
    health = check_response_health(normalized_response)

    summary = {
        "index_pattern": normalized_response.get("index_pattern", ""),
        "query_type": normalized_response.get("query_type", ""),
        "took_ms": normalized_response.get("took_ms", 0),
        "total_hits": normalized_response.get("total_hits", 0),
        "returned_count": normalized_response.get("returned_count", 0),
        "document_count": len(normalized_response.get("documents", [])),
        "health": health,
        "correlation_ids": extract_correlation_ids(normalized_response),
        "ref_ids": extract_ref_ids(normalized_response),
        "error_codes": extract_error_codes(normalized_response)
    }

    return summary
