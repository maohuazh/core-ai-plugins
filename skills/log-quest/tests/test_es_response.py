"""
es_response.py 模块的单元测试。
"""

import unittest
import sys
from pathlib import Path

# 添加 scripts 目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from _lib.es_response import (
    normalize_es_response,
    normalize_hit,
    extract_correlation_ids,
    extract_ref_ids,
    extract_document_ids,
    extract_error_codes,
    extract_business_keys,
    build_timeline,
    check_response_health,
    summarize_response
)


class TestESResponseNormalization(unittest.TestCase):
    """测试 ES 响应归一化。"""

    def setUp(self):
        """设置测试数据。"""
        self.sample_response = {
            "took": 15,
            "timed_out": False,
            "_shards": {
                "total": 5,
                "successful": 5,
                "skipped": 0,
                "failed": 0
            },
            "hits": {
                "total": {
                    "value": 2,
                    "relation": "eq"
                },
                "hits": [
                    {
                        "_index": "action-2026.10.12",
                        "_id": "A1258818F02B8859C9E8",
                        "_score": 1.0,
                        "_source": {
                            "@timestamp": "2026-10-12T10:30:00Z",
                            "id": "A1258818F02B8859C9E8",
                            "app": "order-service",
                            "action": "POST /api/orders",
                            "result": "ERROR",
                            "error_code": "E001",
                            "correlation_id": "A1258818EADBFBE7C5BC",
                            "ref_id": "A1258818EADBFBE7C5BD",
                            "context": {
                                "merchant_id": "d5673e51-9e7b-4e64-957d-767b67df8db7",
                                "order_id": "ORD-123"
                            }
                        }
                    },
                    {
                        "_index": "action-2026.10.12",
                        "_id": "A1258818F02B8859C9E9",
                        "_score": 1.0,
                        "_source": {
                            "@timestamp": "2026-10-12T10:30:01Z",
                            "id": "A1258818F02B8859C9E9",
                            "app": "payment-service",
                            "action": "POST /api/payments",
                            "result": "SUCCESS",
                            "correlation_id": "A1258818EADBFBE7C5BC",
                            "context": {
                                "merchant_id": "d5673e51-9e7b-4e64-957d-767b67df8db7"
                            }
                        }
                    }
                ]
            }
        }

    def test_normalize_es_response_basic(self):
        """测试基础响应归一化。"""
        normalized = normalize_es_response(
            self.sample_response,
            index_pattern="action-*",
            query_type="flow"
        )

        self.assertEqual(normalized["type"], "elasticsearch")
        self.assertEqual(normalized["index_pattern"], "action-*")
        self.assertEqual(normalized["query_type"], "flow")
        self.assertEqual(normalized["took_ms"], 15)
        self.assertEqual(normalized["total_hits"], 2)
        self.assertEqual(normalized["returned_count"], 2)
        self.assertEqual(len(normalized["documents"]), 2)

    def test_normalize_es_response_with_shards(self):
        """测试分片信息归一化。"""
        normalized = normalize_es_response(
            self.sample_response,
            index_pattern="action-*",
            query_type="flow"
        )

        shards = normalized["shards"]
        self.assertEqual(shards["total"], 5)
        self.assertEqual(shards["successful"], 5)
        self.assertEqual(shards["failed"], 0)

    def test_normalize_hit(self):
        """测试单个 hit 归一化。"""
        hit = self.sample_response["hits"]["hits"][0]
        normalized_doc = normalize_hit(hit, "action-*")

        self.assertEqual(normalized_doc["id"], "A1258818F02B8859C9E8")
        self.assertEqual(normalized_doc["index"], "action-2026.10.12")
        self.assertEqual(normalized_doc["timestamp"], "2026-10-12T10:30:00Z")
        self.assertIn("source", normalized_doc)

    def test_extract_correlation_ids(self):
        """测试提取 correlation_id。"""
        normalized = normalize_es_response(
            self.sample_response,
            index_pattern="action-*",
            query_type="flow"
        )

        correlation_ids = extract_correlation_ids(normalized)
        self.assertEqual(len(correlation_ids), 1)
        self.assertIn("A1258818EADBFBE7C5BC", correlation_ids)

    def test_extract_ref_ids(self):
        """测试提取 ref_id。"""
        normalized = normalize_es_response(
            self.sample_response,
            index_pattern="action-*",
            query_type="flow"
        )

        ref_ids = extract_ref_ids(normalized)
        self.assertEqual(len(ref_ids), 1)
        self.assertIn("A1258818EADBFBE7C5BD", ref_ids)

    def test_extract_document_ids(self):
        """测试提取文档 ID。"""
        normalized = normalize_es_response(
            self.sample_response,
            index_pattern="action-*",
            query_type="flow"
        )

        doc_ids = extract_document_ids(normalized)
        self.assertEqual(len(doc_ids), 2)
        self.assertIn("A1258818F02B8859C9E8", doc_ids)
        self.assertIn("A1258818F02B8859C9E9", doc_ids)

    def test_extract_error_codes(self):
        """测试提取 error_code。"""
        normalized = normalize_es_response(
            self.sample_response,
            index_pattern="action-*",
            query_type="flow"
        )

        error_codes = extract_error_codes(normalized)
        self.assertEqual(len(error_codes), 1)
        self.assertIn("E001", error_codes)

    def test_extract_business_keys(self):
        """测试提取业务键。"""
        normalized = normalize_es_response(
            self.sample_response,
            index_pattern="action-*",
            query_type="flow"
        )

        merchant_ids = extract_business_keys(normalized, "merchant_id")
        self.assertEqual(len(merchant_ids), 1)
        self.assertIn("d5673e51-9e7b-4e64-957d-767b67df8db7", merchant_ids)

        order_ids = extract_business_keys(normalized, "order_id")
        self.assertEqual(len(order_ids), 1)
        self.assertIn("ORD-123", order_ids)

    def test_build_timeline(self):
        """测试构建时间线。"""
        normalized = normalize_es_response(
            self.sample_response,
            index_pattern="action-*",
            query_type="flow"
        )

        timeline = build_timeline(normalized)
        self.assertEqual(len(timeline), 2)

        # 验证按时间戳排序
        self.assertLessEqual(
            timeline[0]["timestamp"],
            timeline[1]["timestamp"]
        )

        # 验证第一个条目
        first_entry = timeline[0]
        self.assertEqual(first_entry["id"], "A1258818F02B8859C9E8")
        self.assertEqual(first_entry["service"], "order-service")
        self.assertEqual(first_entry["result"], "ERROR")

    def test_check_response_health_healthy(self):
        """测试健康响应检查。"""
        normalized = normalize_es_response(
            self.sample_response,
            index_pattern="action-*",
            query_type="flow"
        )

        health = check_response_health(normalized)
        self.assertTrue(health["healthy"])
        self.assertTrue(health["shards_healthy"])
        self.assertFalse(health["timed_out"])
        self.assertFalse(health["truncated"])
        self.assertEqual(len(health["warnings"]), 0)

    def test_check_response_health_with_failures(self):
        """测试有失败的响应健康检查。"""
        response_with_failures = {
            "took": 100,
            "timed_out": True,
            "_shards": {
                "total": 5,
                "successful": 3,
                "skipped": 0,
                "failed": 2
            },
            "hits": {
                "total": {"value": 100, "relation": "eq"},
                "hits": [{"_id": "1", "_source": {}}]
            }
        }

        normalized = normalize_es_response(
            response_with_failures,
            index_pattern="action-*",
            query_type="flow"
        )

        health = check_response_health(normalized)
        self.assertFalse(health["healthy"])
        self.assertFalse(health["shards_healthy"])
        self.assertTrue(health["timed_out"])
        self.assertGreater(len(health["warnings"]), 0)

    def test_check_response_health_truncated(self):
        """测试截断响应的健康检查。"""
        truncated_response = {
            "took": 15,
            "timed_out": False,
            "_shards": {
                "total": 5,
                "successful": 5,
                "skipped": 0,
                "failed": 0
            },
            "hits": {
                "total": {"value": 1000, "relation": "gte"},
                "hits": [{"_id": "1", "_source": {}}]
            }
        }

        normalized = normalize_es_response(
            truncated_response,
            index_pattern="action-*",
            query_type="flow"
        )

        health = check_response_health(normalized)
        self.assertTrue(health["truncated"])
        self.assertGreater(len(health["warnings"]), 0)

    def test_summarize_response(self):
        """测试响应摘要。"""
        normalized = normalize_es_response(
            self.sample_response,
            index_pattern="action-*",
            query_type="flow"
        )

        summary = summarize_response(normalized)
        self.assertEqual(summary["index_pattern"], "action-*")
        self.assertEqual(summary["query_type"], "flow")
        self.assertEqual(summary["took_ms"], 15)
        self.assertEqual(summary["total_hits"], 2)
        self.assertEqual(summary["document_count"], 2)
        self.assertIn("health", summary)
        self.assertIn("correlation_ids", summary)

    def test_normalize_empty_response(self):
        """测试空响应归一化。"""
        empty_response = {
            "took": 5,
            "timed_out": False,
            "_shards": {
                "total": 5,
                "successful": 5,
                "skipped": 0,
                "failed": 0
            },
            "hits": {
                "total": {"value": 0, "relation": "eq"},
                "hits": []
            }
        }

        normalized = normalize_es_response(
            empty_response,
            index_pattern="action-*",
            query_type="locate"
        )

        self.assertEqual(normalized["total_hits"], 0)
        self.assertEqual(normalized["returned_count"], 0)
        self.assertEqual(len(normalized["documents"]), 0)

    def test_normalize_hit_with_highlight(self):
        """测试带高亮的 hit 归一化。"""
        hit_with_highlight = {
            "_index": "action-2026.10.12",
            "_id": "A1258818F02B8859C9E8",
            "_score": 1.0,
            "highlight": {
                "error_message": ["<em>Error</em> occurred"]
            },
            "_source": {
                "@timestamp": "2026-10-12T10:30:00Z",
                "id": "A1258818F02B8859C9E8"
            }
        }

        normalized_doc = normalize_hit(hit_with_highlight, "action-*")
        self.assertIn("highlight", normalized_doc)
        self.assertEqual(
            normalized_doc["highlight"]["error_message"],
            ["<em>Error</em> occurred"]
        )


if __name__ == '__main__':
    unittest.main()
