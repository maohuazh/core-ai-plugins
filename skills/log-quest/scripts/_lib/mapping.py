"""
ES 索引映射管理模块。

从用户提供的 _mapping 文件中读取字段类型信息，生成字段缓存，
避免在查询时猜测字段类型（如 .keyword）。
"""

import json
import re
from typing import Any, Dict, List, Optional, Set


class MappingCache:
    """ES 索引映射缓存，提供字段类型查询和白名单验证。"""

    def __init__(self, mapping_data: Dict[str, Any]):
        """
        初始化映射缓存。

        Args:
            mapping_data: 从 _mapping API 返回的原始映射数据
        """
        self._raw = mapping_data
        self._field_types: Dict[str, str] = {}
        self._business_keys: Set[str] = set()
        self._parse_mapping()

    def _parse_mapping(self):
        """解析映射数据，提取字段类型和业务键。"""
        for index_name, index_data in self._raw.items():
            mappings = index_data.get("mappings", {})
            properties = mappings.get("properties", {})
            self._extract_fields(properties, prefix="")

    def _extract_fields(self, properties: Dict[str, Any], prefix: str):
        """递归提取字段类型。"""
        for field_name, field_def in properties.items():
            full_path = f"{prefix}{field_name}" if prefix else field_name

            # 提取字段类型
            if "type" in field_def:
                field_type = field_def["type"]
                self._field_types[full_path] = field_type

                # 识别业务键（在 context 下的 keyword 类型字段）
                if prefix == "context." and field_type == "keyword":
                    self._business_keys.add(field_name)

            # 递归处理嵌套字段
            if "properties" in field_def:
                new_prefix = f"{full_path}."
                self._extract_fields(field_def["properties"], new_prefix)

    def get_field_type(self, field_path: str) -> Optional[str]:
        """
        获取字段类型。

        Args:
            field_path: 字段路径（如 "context.merchant_id"）

        Returns:
            字段类型（如 "keyword"），如果字段不存在返回 None
        """
        return self._field_types.get(field_path)

    def is_keyword_field(self, field_path: str) -> bool:
        """
        判断字段是否为 keyword 类型。

        Args:
            field_path: 字段路径

        Returns:
            True 如果是 keyword 类型
        """
        field_type = self.get_field_type(field_path)
        return field_type == "keyword"

    def is_text_field(self, field_path: str) -> bool:
        """
        判断字段是否为 text 类型。

        Args:
            field_path: 字段路径

        Returns:
            True 如果是 text 类型
        """
        field_type = self.get_field_type(field_path)
        return field_type == "text"

    def get_business_keys(self) -> Set[str]:
        """
        获取所有业务键字段名。

        Returns:
            业务键字段名集合
        """
        return self._business_keys.copy()

    def validate_business_key(self, key_name: str) -> bool:
        """
        验证业务键是否在白名单中。

        Args:
            key_name: 业务键名称

        Returns:
            True 如果是有效的业务键
        """
        return key_name in self._business_keys

    def get_all_fields(self) -> List[str]:
        """
        获取所有已知字段路径。

        Returns:
            字段路径列表
        """
        return list(self._field_types.keys())

    def build_query_field(self, field_path: str) -> str:
        """
        构建查询时使用的字段名。

        根据字段类型决定是否需要添加 .keyword 后缀。

        Args:
            field_path: 原始字段路径

        Returns:
            查询时使用的字段名
        """
        field_type = self.get_field_type(field_path)

        if field_type == "keyword":
            # keyword 字段直接使用
            return field_path
        elif field_type == "text":
            # text 字段需要 .keyword 后缀
            return f"{field_path}.keyword"
        else:
            # 未知类型，返回原字段名
            return field_path


def load_mapping_from_file(file_path: str) -> MappingCache:
    """
    从文件加载映射数据。

    Args:
        file_path: 映射文件路径（JSON 格式）

    Returns:
        MappingCache 实例
    """
    with open(file_path, 'r', encoding='utf-8') as f:
        mapping_data = json.load(f)
    return MappingCache(mapping_data)


def load_mapping_from_string(mapping_json: str) -> MappingCache:
    """
    从 JSON 字符串加载映射数据。

    Args:
        mapping_json: 映射数据的 JSON 字符串

    Returns:
        MappingCache 实例
    """
    mapping_data = json.loads(mapping_json)
    return MappingCache(mapping_data)


def save_mapping_cache(cache: MappingCache, output_path: str):
    """
    保存映射缓存到文件。

    Args:
        cache: MappingCache 实例
        output_path: 输出文件路径
    """
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(cache._raw, f, indent=2, ensure_ascii=False)
