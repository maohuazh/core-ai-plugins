"""
es_query.py 模块的单元测试。
"""

import unittest
import sys
from pathlib import Path

# 添加 scripts 目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from _lib.mapping import MappingCache
from _lib.es_query import ESQueryBuilder, create_query_builder


class TestESQueryBuilder(unittest.TestCase):
    """测试 ES 查询构造器。"""

    def setUp(self):
        """设置测试数据。"""
        # 创建简单的映射缓存
        self.mapping_data = {
            "action-2026.10.12": {
                "mappings": {
                    "properties": {
                        "id": {"type": "keyword"},
                        "correlation_id": {"type": "keyword"},
                        "ref_id": {"type": "keyword"},
                        "result": {"type": "keyword"},
                        "error_code": {"type": "keyword"},
                        "app": {"type": "keyword"},
                        "context": {
                            "properties": {
                                "merchant_id": {"type": "keyword"},
                                "order_id": {"type": "keyword"}
                            }
                        }
                    }
                }
            }
        }
        self.mapping_cache = MappingCache(self.mapping_data)
        self.builder = ESQueryBuilder(self.mapping_cache)

    def test_build_locate_query(self):
        """测试定位查询。"""
        query = self.builder.build_locate_query(
            index_pattern="action-*",
            log_id="A1258818F02B8859C9E8"
        )

        self.assertIn("query", query)
        self.assertIn("ids", query["query"])
        self.assertEqual(query["query"]["ids"]["values"], ["A1258818F02B8859C9E8"])
        self.assertEqual(query["size"], 1)

    def test_build_flow_query_basic(self):
        """测试基础业务流查询。"""
        query = self.builder.build_flow_query(
            index_pattern="action-*",
            correlation_id="A1258818EADBFBE7C5BC"
        )

        self.assertIn("query", query)
        self.assertIn("bool", query["query"])
        self.assertIn("must", query["query"]["bool"])
        self.assertEqual(len(query["query"]["bool"]["must"]), 1)
        self.assertEqual(query["size"], 1000)

    def test_build_flow_query_with_time_range(self):
        """测试带时间范围的业务流查询。"""
        time_range = {
            "gte": "2026-10-12T00:00:00Z",
            "lte": "2026-10-12T23:59:59Z"
        }
        query = self.builder.build_flow_query(
            index_pattern="action-*",
            correlation_id="A1258818EADBFBE7C5BC",
            time_range=time_range,
            size=500
        )

        self.assertEqual(len(query["query"]["bool"]["must"]), 2)
        self.assertEqual(query["size"], 500)
        self.assertIn("sort", query)

    def test_build_chain_query(self):
        """测试调用链查询。"""
        query = self.builder.build_chain_query(
            index_pattern="action-*",
            ref_id="A1258818EADBFBE7C5BC"
        )

        self.assertIn("query", query)
        self.assertIn("bool", query["query"])
        self.assertIn("must", query["query"]["bool"])
        self.assertEqual(len(query["query"]["bool"]["must"]), 1)

    def test_build_keys_query_valid(self):
        """测试有效的业务键查询。"""
        query = self.builder.build_keys_query(
            index_pattern="action-*",
            business_key="merchant_id",
            business_value="d5673e51-9e7b-4e64-957d-767b67df8db7"
        )

        self.assertIn("query", query)
        self.assertIn("bool", query["query"])
        self.assertIn("must", query["query"]["bool"])
        self.assertEqual(len(query["query"]["bool"]["must"]), 1)

    def test_build_keys_query_invalid(self):
        """测试无效的业务键查询。"""
        with self.assertRaises(ValueError) as context:
            self.builder.build_keys_query(
                index_pattern="action-*",
                business_key="invalid_key",
                business_value="value"
            )

        self.assertIn("not in the whitelist", str(context.exception))

    def test_build_trace_query(self):
        """测试 trace 查询。"""
        query = self.builder.build_trace_query(
            index_pattern="trace-*",
            trace_ids=["A1258818F02B8859C9E8", "A1258818F02B8859C9E9"]
        )

        self.assertIn("query", query)
        self.assertIn("ids", query["query"])
        self.assertEqual(len(query["query"]["ids"]["values"]), 2)

    def test_build_error_query_basic(self):
        """测试基础错误查询。"""
        query = self.builder.build_error_query(
            index_pattern="action-*"
        )

        self.assertIn("query", query)
        self.assertIn("bool", query["query"])
        self.assertIn("must", query["query"]["bool"])
        # 至少包含 result=ERROR 条件
        self.assertGreaterEqual(len(query["query"]["bool"]["must"]), 1)

    def test_build_error_query_with_filters(self):
        """测试带过滤条件的错误查询。"""
        query = self.builder.build_error_query(
            index_pattern="action-*",
            error_code="E001",
            service="order-service",
            time_range={
                "gte": "2026-10-12T00:00:00Z",
                "lte": "2026-10-12T23:59:59Z"
            }
        )

        # 应该包含 result=ERROR, error_code, app, time_range
        self.assertEqual(len(query["query"]["bool"]["must"]), 4)

    def test_add_highlighting(self):
        """测试添加高亮配置。"""
        query = self.builder.build_locate_query(
            index_pattern="action-*",
            log_id="A1258818F02B8859C9E8"
        )

        query = self.builder.add_highlighting(
            query,
            fields=["error_message", "context.description"]
        )

        self.assertIn("highlight", query)
        self.assertIn("fields", query["highlight"])

    def test_add_source_filter(self):
        """测试添加 _source 过滤。"""
        query = self.builder.build_locate_query(
            index_pattern="action-*",
            log_id="A1258818F02B8859C9E8"
        )

        query = self.builder.add_source_filter(
            query,
            includes=["id", "error_code", "context.merchant_id"]
        )

        self.assertIn("_source", query)
        self.assertIn("includes", query["_source"])
        self.assertEqual(len(query["_source"]["includes"]), 3)

    def test_query_builder_without_mapping(self):
        """测试没有映射缓存的查询构造器。"""
        builder = ESQueryBuilder()

        query = builder.build_locate_query(
            index_pattern="action-*",
            log_id="A1258818F02B8859C9E8"
        )

        self.assertIn("query", query)

    def test_build_query_field_with_mapping(self):
        """测试带映射的字段名构建。"""
        # keyword 字段应该直接使用
        self.assertEqual(
            self.builder._build_query_field("id"),
            "id"
        )

        # context.merchant_id 是 keyword，应该直接使用
        self.assertEqual(
            self.builder._build_query_field("context.merchant_id"),
            "context.merchant_id"
        )

    def test_build_query_field_without_mapping(self):
        """测试没有映射的字段名构建。"""
        builder = ESQueryBuilder()

        # 没有映射时应该直接使用原始字段名
        self.assertEqual(
            builder._build_query_field("id"),
            "id"
        )


class TestCreateQueryBuilder(unittest.TestCase):
    """测试查询构造器工厂方法。"""

    def test_create_with_mapping(self):
        """测试创建带映射的查询构造器。"""
        mapping_data = {
            "action-2026.10.12": {
                "mappings": {
                    "properties": {
                        "id": {"type": "keyword"}
                    }
                }
            }
        }
        mapping_cache = MappingCache(mapping_data)

        builder = create_query_builder(mapping_cache)

        self.assertIsNotNone(builder)
        self.assertEqual(builder.mapping_cache, mapping_cache)

    def test_create_without_mapping(self):
        """测试创建不带映射的查询构造器。"""
        builder = create_query_builder()

        self.assertIsNotNone(builder)
        self.assertIsNone(builder.mapping_cache)


if __name__ == '__main__':
    unittest.main()
