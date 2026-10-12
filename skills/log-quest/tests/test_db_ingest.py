"""db_ingest 模块测试"""
import unittest
import json
from pathlib import Path
from datetime import datetime, timezone
import sys

# 添加 scripts 目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from _lib.db_ingest import ingest_response, ingest_multiple, summarize_db_results
from _lib.run_dir import RunDir
from _lib.clock import parse_timestamp


class TestDbIngest(unittest.TestCase):
    """测试数据库响应解析"""

    def setUp(self):
        """创建临时 run 目录"""
        import tempfile
        self.tmp_dir = tempfile.mkdtemp()
        self.root = Path(self.tmp_dir) / ".logquest"
        self.root.mkdir(parents=True)
        self.run_dir = RunDir.create(
            root=self.root,
            investigation_id="inv-20261012-001",
            environment="test",
            moment=parse_timestamp("2026-10-12T09:00:00Z")
        )

    def tearDown(self):
        """清理临时目录"""
        import shutil
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_ingest_completed_response(self):
        """测试成功响应的解析"""
        response = {
            "evidence_id": "server-ev-001",
            "status": "completed",
            "rows": [{"id": 1, "name": "test"}],
            "row_count": 1,
            "warnings": [],
            "error": None,
            "datasource_id": "test-db",
            "datasource_role": "primary"
        }

        evidence = ingest_response(self.run_dir, response, hypothesis_id="H-001")

        self.assertEqual(evidence["kind"], "sql")
        self.assertEqual(evidence["status"], "completed")
        self.assertEqual(evidence["document_id"], "server-ev-001")
        self.assertEqual(evidence["note"], "H-001")

    def test_ingest_no_rows_response(self):
        """测试无结果响应的解析"""
        response = {
            "evidence_id": "server-ev-002",
            "status": "no_rows",
            "rows": [],
            "row_count": 0,
            "warnings": [],
            "error": None,
            "datasource_id": "test-db",
            "datasource_role": "primary"
        }

        evidence = ingest_response(self.run_dir, response)

        self.assertEqual(evidence["kind"], "sql")
        self.assertEqual(evidence["status"], "no_rows")
        self.assertEqual(evidence["document_id"], "server-ev-002")

    def test_ingest_denied_response_adds_limitation(self):
        """测试拒绝响应会添加限制记录"""
        response = {
            "evidence_id": "server-ev-003",
            "status": "denied",
            "rows": [],
            "row_count": 0,
            "warnings": [],
            "error": {"code": "ACCESS_DENIED", "message": "权限不足"},
            "datasource_id": "test-db",
            "datasource_role": "primary"
        }

        evidence = ingest_response(self.run_dir, response)

        self.assertEqual(evidence["status"], "denied")

        # 检查限制记录
        limitations = self.run_dir.state.get("limitations", [])
        self.assertEqual(len(limitations), 1)
        self.assertEqual(limitations[0]["type"], "db_query_failed")
        self.assertEqual(limitations[0]["evidence_id"], evidence["evidence_id"])
        self.assertEqual(limitations[0]["status"], "denied")

    def test_ingest_timeout_response_adds_limitation(self):
        """测试超时响应会添加限制记录"""
        response = {
            "evidence_id": "server-ev-004",
            "status": "timeout",
            "rows": [],
            "row_count": 0,
            "warnings": [],
            "error": {"code": "TIMEOUT", "message": "查询超时"},
            "datasource_id": "test-db",
            "datasource_role": "primary"
        }

        evidence = ingest_response(self.run_dir, response)

        self.assertEqual(evidence["status"], "timeout")

        limitations = self.run_dir.state.get("limitations", [])
        self.assertEqual(len(limitations), 1)
        self.assertEqual(limitations[0]["status"], "timeout")

    def test_ingest_unavailable_response_adds_limitation(self):
        """测试不可用响应会添加限制记录"""
        response = {
            "evidence_id": "server-ev-005",
            "status": "unavailable",
            "rows": [],
            "row_count": 0,
            "warnings": [],
            "error": {"code": "UNAVAILABLE", "message": "数据库不可用"},
            "datasource_id": "test-db",
            "datasource_role": "primary"
        }

        evidence = ingest_response(self.run_dir, response)

        self.assertEqual(evidence["status"], "unavailable")

        limitations = self.run_dir.state.get("limitations", [])
        self.assertEqual(len(limitations), 1)
        self.assertEqual(limitations[0]["status"], "unavailable")

    def test_ingest_with_warnings(self):
        """测试带有警告的响应"""
        response = {
            "evidence_id": "server-ev-006",
            "status": "completed",
            "rows": [{"id": 1}],
            "row_count": 1,
            "warnings": [{"code": "DEPRECATED", "message": "使用了弃用的字段"}],
            "error": None,
            "datasource_id": "test-db",
            "datasource_role": "primary"
        }

        evidence = ingest_response(self.run_dir, response)

        self.assertEqual(evidence["status"], "completed")

    def test_ingest_truncated_response(self):
        """测试截断响应的解析"""
        response = {
            "evidence_id": "server-ev-007",
            "status": "truncated",
            "rows": [{"id": i} for i in range(100)],
            "row_count": 100,
            "warnings": [{"code": "TRUNCATED", "message": "结果被截断"}],
            "error": None,
            "datasource_id": "test-db",
            "datasource_role": "primary"
        }

        evidence = ingest_response(self.run_dir, response)

        self.assertEqual(evidence["status"], "truncated")

    def test_ingest_invalid_response(self):
        """测试无效状态的响应"""
        response = {
            "evidence_id": "server-ev-008",
            "status": "invalid",
            "rows": [],
            "row_count": 0,
            "warnings": [],
            "error": {"code": "INVALID_QUERY", "message": "查询语法错误"},
            "datasource_id": "test-db",
            "datasource_role": "primary"
        }

        evidence = ingest_response(self.run_dir, response)

        self.assertEqual(evidence["status"], "invalid")

    def test_ingest_failed_response(self):
        """测试失败响应的解析"""
        response = {
            "evidence_id": "server-ev-009",
            "status": "failed",
            "rows": [],
            "row_count": 0,
            "warnings": [],
            "error": {"code": "INTERNAL_ERROR", "message": "内部错误"},
            "datasource_id": "test-db",
            "datasource_role": "primary"
        }

        evidence = ingest_response(self.run_dir, response)

        self.assertEqual(evidence["status"], "failed")

    def test_ingest_multiple_responses(self):
        """测试批量解析响应"""
        responses = [
            {
                "evidence_id": f"server-ev-{i:03d}",
                "status": "completed" if i % 2 == 0 else "no_rows",
                "rows": [{"id": i}] if i % 2 == 0 else [],
                "row_count": 1 if i % 2 == 0 else 0,
                "warnings": [],
                "error": None,
                "datasource_id": "test-db",
                "datasource_role": "primary"
            }
            for i in range(5)
        ]

        evidences = ingest_multiple(self.run_dir, responses, hypothesis_id="H-002")

        self.assertEqual(len(evidences), 5)
        for i, evidence in enumerate(evidences):
            self.assertEqual(evidence["kind"], "sql")
            expected_status = "completed" if i % 2 == 0 else "no_rows"
            self.assertEqual(evidence["status"], expected_status)
            self.assertEqual(evidence["note"], "H-002")

    def test_ingest_creates_derived_file(self):
        """测试解析后会创建 derived 文件"""
        response = {
            "evidence_id": "server-ev-010",
            "status": "completed",
            "rows": [{"id": 1, "value": "test"}],
            "row_count": 1,
            "warnings": [],
            "error": None,
            "datasource_id": "test-db",
            "datasource_role": "primary"
        }

        evidence = ingest_response(self.run_dir, response)
        evidence_id = evidence["evidence_id"]

        # 检查 derived 文件是否存在
        derived_path = self.run_dir.derived_path(f"db-{evidence_id}.json")
        self.assertTrue(derived_path.exists())

        # 验证文件内容
        with open(derived_path, "r", encoding="utf-8") as f:
            record = json.load(f)

        self.assertEqual(record["server_evidence_id"], "server-ev-010")
        self.assertEqual(record["status"], "completed")
        self.assertEqual(record["row_count"], 1)

    def test_summarize_db_results_empty(self):
        """测试空结果的汇总"""
        summary = summarize_db_results(self.run_dir)

        self.assertEqual(summary["total"], 0)
        self.assertEqual(summary["by_status"], {})
        self.assertEqual(summary["total_rows"], 0)

    def test_summarize_db_results(self):
        """测试汇总统计"""
        # 插入多个响应
        responses = [
            {
                "evidence_id": "server-ev-011",
                "status": "completed",
                "rows": [{"id": 1}, {"id": 2}],
                "row_count": 2,
                "warnings": [],
                "error": None,
                "datasource_id": "test-db",
                "datasource_role": "primary"
            },
            {
                "evidence_id": "server-ev-012",
                "status": "completed",
                "rows": [{"id": 3}],
                "row_count": 1,
                "warnings": [],
                "error": None,
                "datasource_id": "test-db",
                "datasource_role": "primary"
            },
            {
                "evidence_id": "server-ev-013",
                "status": "no_rows",
                "rows": [],
                "row_count": 0,
                "warnings": [],
                "error": None,
                "datasource_id": "test-db",
                "datasource_role": "primary"
            },
        ]

        ingest_multiple(self.run_dir, responses)

        summary = summarize_db_results(self.run_dir)

        self.assertEqual(summary["total"], 3)
        self.assertEqual(summary["by_status"]["completed"], 2)
        self.assertEqual(summary["by_status"]["no_rows"], 1)
        self.assertEqual(summary["total_rows"], 3)

    def test_ingest_with_custom_timestamp(self):
        """测试使用自定义时间戳"""
        custom_time = parse_timestamp("2026-10-12T10:30:00Z")

        response = {
            "evidence_id": "server-ev-014",
            "status": "completed",
            "rows": [{"id": 1}],
            "row_count": 1,
            "warnings": [],
            "error": None,
            "datasource_id": "test-db",
            "datasource_role": "primary"
        }

        evidence = ingest_response(self.run_dir, response, timestamp=custom_time)

        # 检查 derived 文件中的时间戳
        evidence_id = evidence["evidence_id"]
        derived_path = self.run_dir.derived_path(f"db-{evidence_id}.json")

        with open(derived_path, "r", encoding="utf-8") as f:
            record = json.load(f)

        self.assertEqual(record["queried_at"], "2026-10-12T10:30:00+00:00")

    def test_ingest_without_datasource_info(self):
        """测试缺少数据源信息的响应"""
        response = {
            "evidence_id": "server-ev-015",
            "status": "completed",
            "rows": [],
            "row_count": 0,
            "warnings": [],
            "error": None
        }

        # 不应该抛出异常
        evidence = ingest_response(self.run_dir, response)
        self.assertEqual(evidence["kind"], "sql")


if __name__ == "__main__":
    unittest.main()
