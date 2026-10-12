"""
mapping.py 模块的单元测试。
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

# 添加 scripts 目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from _lib.mapping import (
    MappingCache,
    load_mapping_from_file,
    load_mapping_from_string,
    save_mapping_cache,
)


class TestMappingCache(unittest.TestCase):
    """测试 MappingCache 类。"""

    def setUp(self):
        """设置测试数据。"""
        self.sample_mapping = {
            "action-2026.10.12": {
                "mappings": {
                    "properties": {
                        "id": {"type": "keyword"},
                        "timestamp": {"type": "date"},
                        "error_code": {"type": "keyword"},
                        "error_message": {"type": "text"},
                        "context": {
                            "properties": {
                                "merchant_id": {"type": "keyword"},
                                "order_id": {"type": "keyword"},
                                "description": {"type": "text"}
                            }
                        },
                        "stats": {
                            "properties": {
                                "count": {"type": "integer"},
                                "duration": {"type": "long"}
                            }
                        }
                    }
                }
            }
        }
        self.cache = MappingCache(self.sample_mapping)

    def test_get_field_type_keyword(self):
        """测试获取 keyword 类型字段。"""
        self.assertEqual(self.cache.get_field_type("id"), "keyword")
        self.assertEqual(self.cache.get_field_type("context.merchant_id"), "keyword")

    def test_get_field_type_text(self):
        """测试获取 text 类型字段。"""
        self.assertEqual(self.cache.get_field_type("error_message"), "text")
        self.assertEqual(self.cache.get_field_type("context.description"), "text")

    def test_get_field_type_other(self):
        """测试获取其他类型字段。"""
        self.assertEqual(self.cache.get_field_type("timestamp"), "date")
        self.assertEqual(self.cache.get_field_type("stats.count"), "integer")

    def test_get_field_type_nonexistent(self):
        """测试获取不存在的字段。"""
        self.assertIsNone(self.cache.get_field_type("nonexistent"))

    def test_is_keyword_field(self):
        """测试 keyword 字段判断。"""
        self.assertTrue(self.cache.is_keyword_field("id"))
        self.assertTrue(self.cache.is_keyword_field("context.merchant_id"))
        self.assertFalse(self.cache.is_keyword_field("error_message"))
        self.assertFalse(self.cache.is_keyword_field("timestamp"))

    def test_is_text_field(self):
        """测试 text 字段判断。"""
        self.assertTrue(self.cache.is_text_field("error_message"))
        self.assertTrue(self.cache.is_text_field("context.description"))
        self.assertFalse(self.cache.is_text_field("id"))
        self.assertFalse(self.cache.is_text_field("timestamp"))

    def test_get_business_keys(self):
        """测试获取业务键。"""
        business_keys = self.cache.get_business_keys()
        self.assertEqual(business_keys, {"merchant_id", "order_id"})

    def test_validate_business_key(self):
        """测试业务键验证。"""
        self.assertTrue(self.cache.validate_business_key("merchant_id"))
        self.assertTrue(self.cache.validate_business_key("order_id"))
        self.assertFalse(self.cache.validate_business_key("description"))
        self.assertFalse(self.cache.validate_business_key("nonexistent"))

    def test_get_all_fields(self):
        """测试获取所有字段。"""
        all_fields = self.cache.get_all_fields()
        expected_fields = {
            "id", "timestamp", "error_code", "error_message",
            "context.merchant_id", "context.order_id", "context.description",
            "stats.count", "stats.duration"
        }
        self.assertEqual(set(all_fields), expected_fields)

    def test_build_query_field_keyword(self):
        """测试构建查询字段 - keyword 类型。"""
        self.assertEqual(self.cache.build_query_field("id"), "id")
        self.assertEqual(self.cache.build_query_field("context.merchant_id"), "context.merchant_id")

    def test_build_query_field_text(self):
        """测试构建查询字段 - text 类型。"""
        self.assertEqual(self.cache.build_query_field("error_message"), "error_message.keyword")
        self.assertEqual(self.cache.build_query_field("context.description"), "context.description.keyword")

    def test_build_query_field_unknown(self):
        """测试构建查询字段 - 未知类型。"""
        self.assertEqual(self.cache.build_query_field("nonexistent"), "nonexistent")

    def test_empty_mapping(self):
        """测试空映射。"""
        cache = MappingCache({})
        self.assertEqual(cache.get_all_fields(), [])
        self.assertEqual(cache.get_business_keys(), set())

    def test_multiple_indices(self):
        """测试多个索引。"""
        multi_mapping = {
            "action-2026.10.12": {
                "mappings": {
                    "properties": {
                        "field1": {"type": "keyword"}
                    }
                }
            },
            "action-2026.10.13": {
                "mappings": {
                    "properties": {
                        "field2": {"type": "text"}
                    }
                }
            }
        }
        cache = MappingCache(multi_mapping)
        self.assertEqual(cache.get_field_type("field1"), "keyword")
        self.assertEqual(cache.get_field_type("field2"), "text")


class TestLoadMappingFromFile(unittest.TestCase):
    """测试从文件加载映射。"""

    def test_load_mapping_from_file(self):
        """测试从文件加载映射。"""
        mapping_data = {
            "action-2026.10.12": {
                "mappings": {
                    "properties": {
                        "id": {"type": "keyword"}
                    }
                }
            }
        }

        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            json.dump(mapping_data, f)
            temp_path = f.name

        try:
            cache = load_mapping_from_file(temp_path)
            self.assertEqual(cache.get_field_type("id"), "keyword")
        finally:
            os.unlink(temp_path)

    def test_load_mapping_from_string(self):
        """测试从字符串加载映射。"""
        mapping_json = json.dumps({
            "action-2026.10.12": {
                "mappings": {
                    "properties": {
                        "id": {"type": "keyword"}
                    }
                }
            }
        })

        cache = load_mapping_from_string(mapping_json)
        self.assertEqual(cache.get_field_type("id"), "keyword")


class TestSaveMappingCache(unittest.TestCase):
    """测试保存映射缓存。"""

    def test_save_mapping_cache(self):
        """测试保存映射缓存。"""
        mapping_data = {
            "action-2026.10.12": {
                "mappings": {
                    "properties": {
                        "id": {"type": "keyword"}
                    }
                }
            }
        }
        cache = MappingCache(mapping_data)

        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            temp_path = f.name

        try:
            save_mapping_cache(cache, temp_path)

            with open(temp_path, 'r', encoding='utf-8') as f:
                loaded_data = json.load(f)

            self.assertEqual(loaded_data, mapping_data)
        finally:
            os.unlink(temp_path)


class TestMappingEdgeCases(unittest.TestCase):
    """测试边界情况。"""

    def test_deeply_nested_fields(self):
        """测试深层嵌套字段。"""
        mapping_data = {
            "index": {
                "mappings": {
                    "properties": {
                        "level1": {
                            "properties": {
                                "level2": {
                                    "properties": {
                                        "level3": {"type": "keyword"}
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
        cache = MappingCache(mapping_data)
        self.assertEqual(cache.get_field_type("level1.level2.level3"), "keyword")

    def test_missing_mappings(self):
        """测试缺少 mappings 的情况。"""
        mapping_data = {
            "index": {
                # 没有 mappings
            }
        }
        cache = MappingCache(mapping_data)
        self.assertEqual(cache.get_all_fields(), [])

    def test_missing_properties(self):
        """测试缺少 properties 的情况。"""
        mapping_data = {
            "index": {
                "mappings": {
                    # 没有 properties
                }
            }
        }
        cache = MappingCache(mapping_data)
        self.assertEqual(cache.get_all_fields(), [])


if __name__ == '__main__':
    unittest.main()
