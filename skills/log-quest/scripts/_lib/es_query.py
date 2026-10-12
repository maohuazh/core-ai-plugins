"""
Elasticsearch 查询构造模块。

提供标准化的查询 DSL 构造方法，确保查询符合规范并正确处理字段类型。
"""

from typing import Any, Dict, List, Optional
from .mapping import MappingCache


class ESQueryBuilder:
    """ES 查询构造器，基于 MappingCache 生成安全的查询 DSL。"""

    def __init__(self, mapping_cache: Optional[MappingCache] = None):
        """
        初始化查询构造器。

        Args:
            mapping_cache: 映射缓存，用于字段类型检查
        """
        self.mapping_cache = mapping_cache

    def _build_query_field(self, field_path: str) -> str:
        """
        构建查询时使用的字段名。

        如果有 mapping_cache，根据字段类型决定是否需要添加 .keyword 后缀。
        否则直接使用原始字段名。

        Args:
            field_path: 原始字段路径

        Returns:
            查询时使用的字段名
        """
        if self.mapping_cache:
            return self.mapping_cache.build_query_field(field_path)
        return field_path

    def build_locate_query(
        self,
        index_pattern: str,
        log_id: str,
        size: int = 1
    ) -> Dict[str, Any]:
        """
        构造定位查询（阶段 A）：根据 _id 查找单条日志。

        Args:
            index_pattern: 索引模式（如 "action-*"）
            log_id: 日志 ID
            size: 返回文档数量

        Returns:
            ES 查询 DSL
        """
        return {
            "query": {
                "ids": {
                    "values": [log_id]
                }
            },
            "size": size
        }

    def build_flow_query(
        self,
        index_pattern: str,
        correlation_id: str,
        time_range: Optional[Dict[str, str]] = None,
        size: int = 1000,
        sort_by_timestamp: bool = True
    ) -> Dict[str, Any]:
        """
        构造业务流查询（阶段 B）：根据 correlation_id 查找同一业务流的所有日志。

        Args:
            index_pattern: 索引模式
            correlation_id: 业务流关联 ID
            time_range: 时间范围 {"gte": "...", "lte": "..."}
            size: 返回文档数量上限
            sort_by_timestamp: 是否按时间戳排序

        Returns:
            ES 查询 DSL
        """
        # 构造 must 条件
        must = []

        # correlation_id 查询
        query_field = self._build_query_field("correlation_id")
        must.append({
            "term": {
                query_field: correlation_id
            }
        })

        # 时间范围查询
        if time_range:
            must.append({
                "range": {
                    "@timestamp": time_range
                }
            })

        query = {
            "bool": {
                "must": must
            }
        }

        result = {
            "query": query,
            "size": size
        }

        # 排序
        if sort_by_timestamp:
            result["sort"] = [
                {"@timestamp": {"order": "asc"}}
            ]

        return result

    def build_chain_query(
        self,
        index_pattern: str,
        ref_id: str,
        time_range: Optional[Dict[str, str]] = None,
        size: int = 100
    ) -> Dict[str, Any]:
        """
        构造调用链查询（阶段 C）：根据 ref_id 查找上游请求。

        Args:
            index_pattern: 索引模式
            ref_id: 引用 ID（上游请求的 id）
            time_range: 时间范围
            size: 返回文档数量上限

        Returns:
            ES 查询 DSL
        """
        must = []

        # id 查询（查找上游请求）
        query_field = self._build_query_field("id")
        must.append({
            "term": {
                query_field: ref_id
            }
        })

        # 时间范围查询
        if time_range:
            must.append({
                "range": {
                    "@timestamp": time_range
                }
            })

        return {
            "query": {
                "bool": {
                    "must": must
                }
            },
            "size": size
        }

    def build_keys_query(
        self,
        index_pattern: str,
        business_key: str,
        business_value: str,
        time_range: Optional[Dict[str, str]] = None,
        size: int = 500
    ) -> Dict[str, Any]:
        """
        构造业务键查询（阶段 D）：根据业务键查找相关日志。

        Args:
            index_pattern: 索引模式
            business_key: 业务键名称（如 "merchant_id"）
            business_value: 业务键值
            time_range: 时间范围
            size: 返回文档数量上限

        Returns:
            ES 查询 DSL
        """
        # 验证业务键（如果有 mapping_cache）
        if self.mapping_cache and not self.mapping_cache.validate_business_key(business_key):
            raise ValueError(
                f"Business key '{business_key}' is not in the whitelist. "
                f"Valid keys: {self.mapping_cache.get_business_keys()}"
            )

        must = []

        # 业务键查询
        field_path = f"context.{business_key}"
        query_field = self._build_query_field(field_path)
        must.append({
            "term": {
                query_field: business_value
            }
        })

        # 时间范围查询
        if time_range:
            must.append({
                "range": {
                    "@timestamp": time_range
                }
            })

        return {
            "query": {
                "bool": {
                    "must": must
                }
            },
            "size": size
        }

    def build_trace_query(
        self,
        index_pattern: str,
        trace_ids: List[str],
        size: int = 100
    ) -> Dict[str, Any]:
        """
        构造 trace 查询（阶段 E）：根据 action 日志 ID 查找对应的 trace 详情。

        Args:
            index_pattern: trace 索引模式（如 "trace-*"）
            trace_ids: action 日志 ID 列表（trace 索引的 _id）
            size: 返回文档数量上限

        Returns:
            ES 查询 DSL
        """
        return {
            "query": {
                "ids": {
                    "values": trace_ids
                }
            },
            "size": size
        }

    def build_error_query(
        self,
        index_pattern: str,
        error_code: Optional[str] = None,
        service: Optional[str] = None,
        time_range: Optional[Dict[str, str]] = None,
        size: int = 100
    ) -> Dict[str, Any]:
        """
        构造错误日志查询：根据错误码或服务名查找错误日志。

        Args:
            index_pattern: 索引模式
            error_code: 错误码
            service: 服务名
            time_range: 时间范围
            size: 返回文档数量上限

        Returns:
            ES 查询 DSL
        """
        must = []

        # 结果必须是 ERROR
        result_field = self._build_query_field("result")
        must.append({
            "term": {
                result_field: "ERROR"
            }
        })

        # 错误码
        if error_code:
            error_code_field = self._build_query_field("error_code")
            must.append({
                "term": {
                    error_code_field: error_code
                }
            })

        # 服务名
        if service:
            service_field = self._build_query_field("app")
            must.append({
                "term": {
                    service_field: service
                }
            })

        # 时间范围
        if time_range:
            must.append({
                "range": {
                    "@timestamp": time_range
                }
            })

        return {
            "query": {
                "bool": {
                    "must": must
                }
            },
            "size": size,
            "sort": [
                {"@timestamp": {"order": "desc"}}
            ]
        }

    def add_highlighting(
        self,
        query: Dict[str, Any],
        fields: List[str]
    ) -> Dict[str, Any]:
        """
        为查询添加高亮配置。

        Args:
            query: 原始查询 DSL
            fields: 需要高亮的字段列表

        Returns:
            添加了高亮配置的查询 DSL
        """
        highlight_fields = {}
        for field in fields:
            query_field = self._build_query_field(field)
            highlight_fields[query_field] = {}

        query["highlight"] = {
            "fields": highlight_fields
        }

        return query

    def add_source_filter(
        self,
        query: Dict[str, Any],
        includes: List[str]
    ) -> Dict[str, Any]:
        """
        为查询添加 _source 过滤，只返回指定字段。

        Args:
            query: 原始查询 DSL
            includes: 需要返回的字段列表

        Returns:
            添加了 _source 过滤的查询 DSL
        """
        query["_source"] = {
            "includes": includes
        }

        return query


def create_query_builder(mapping_cache: Optional[MappingCache] = None) -> ESQueryBuilder:
    """
    创建查询构造器的工厂方法。

    Args:
        mapping_cache: 映射缓存

    Returns:
        ESQueryBuilder 实例
    """
    return ESQueryBuilder(mapping_cache)
