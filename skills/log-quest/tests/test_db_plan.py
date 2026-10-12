"""Tests for database query request planning."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from _lib import contract
from _lib.db_plan import (
    plan_mongo_aggregate,
    plan_mongo_find,
    plan_sql,
)
from _lib.envelope import VerbError


class TestPlanSql(unittest.TestCase):
    """Test SQL query request planning."""

    def test_plan_sql_minimal(self):
        """Test minimal SQL query plan."""
        result = plan_sql(
            investigation_id="inv-20261012-001",
            primary_datasource_id="mysql-report-db",
            datasource_id="mysql-report-db-ro",
            source_log_id="action-2026.10.12-abc123",
            sql="SELECT * FROM orders WHERE merchant_id = :merchant_id",
            parameters={"merchant_id": "d5673e51-9e7b-4e64-957d-767b67df8db7"},
        )

        self.assertEqual(result["investigation_id"], "inv-20261012-001")
        self.assertEqual(result["primary_datasource_id"], "mysql-report-db")
        self.assertEqual(result["datasource_id"], "mysql-report-db-ro")
        self.assertEqual(result["source_log_id"], "action-2026.10.12-abc123")
        self.assertEqual(result["sql"], "SELECT * FROM orders WHERE merchant_id = :merchant_id")
        self.assertEqual(result["parameters"]["merchant_id"], "d5673e51-9e7b-4e64-957d-767b67df8db7")

    def test_plan_sql_with_optional_fields(self):
        """Test SQL query plan with optional fields."""
        result = plan_sql(
            investigation_id="inv-20261012-001",
            primary_datasource_id="mysql-report-db",
            datasource_id="mysql-report-db-ro",
            source_log_id="action-2026.10.12-abc123",
            sql="SELECT * FROM orders",
            correlation_log_ids=["trace-2026.10.12-def456"],
            timeout_ms=5000,
            max_rows=100,
        )

        self.assertEqual(result["correlation_log_ids"], ["trace-2026.10.12-def456"])
        self.assertEqual(result["timeout_ms"], 5000)
        self.assertEqual(result["max_rows"], 100)

    def test_plan_sql_requires_investigation_id(self):
        """Test that investigation_id is required."""
        with self.assertRaises(VerbError) as cm:
            plan_sql(
                investigation_id="",
                primary_datasource_id="mysql-report-db",
                datasource_id="mysql-report-db-ro",
                source_log_id="action-2026.10.12-abc123",
                sql="SELECT 1",
            )
        self.assertEqual(cm.exception.code, "INPUT_INVALID")

    def test_plan_sql_requires_source_log_id(self):
        """Test that source_log_id is required."""
        with self.assertRaises(VerbError) as cm:
            plan_sql(
                investigation_id="inv-20261012-001",
                primary_datasource_id="mysql-report-db",
                datasource_id="mysql-report-db-ro",
                source_log_id="",
                sql="SELECT 1",
            )
        self.assertEqual(cm.exception.code, "INPUT_INVALID")

    def test_plan_sql_requires_sql(self):
        """Test that sql is required."""
        with self.assertRaises(VerbError) as cm:
            plan_sql(
                investigation_id="inv-20261012-001",
                primary_datasource_id="mysql-report-db",
                datasource_id="mysql-report-db-ro",
                source_log_id="action-2026.10.12-abc123",
                sql="",
            )
        self.assertEqual(cm.exception.code, "INPUT_INVALID")


class TestPlanMongoAggregate(unittest.TestCase):
    """Test MongoDB aggregate query request planning."""

    def test_plan_mongo_aggregate_minimal(self):
        """Test minimal MongoDB aggregate query plan."""
        result = plan_mongo_aggregate(
            investigation_id="inv-20261012-001",
            primary_datasource_id="mongo-report-db",
            datasource_id="mongo-report-db-ro",
            source_log_id="action-2026.10.12-abc123",
            database="report_db",
            collection="orders",
            pipeline=[{"$match": {"merchant_id": "d5673e51-9e7b-4e64-957d-767b67df8db7"}}],
        )

        self.assertEqual(result["investigation_id"], "inv-20261012-001")
        self.assertEqual(result["primary_datasource_id"], "mongo-report-db")
        self.assertEqual(result["datasource_id"], "mongo-report-db-ro")
        self.assertEqual(result["source_log_id"], "action-2026.10.12-abc123")
        self.assertEqual(result["database"], "report_db")
        self.assertEqual(result["collection"], "orders")
        self.assertEqual(len(result["pipeline"]), 1)
        self.assertEqual(result["pipeline"][0]["$match"]["merchant_id"], "d5673e51-9e7b-4e64-957d-767b67df8db7")

    def test_plan_mongo_aggregate_requires_pipeline(self):
        """Test that pipeline is required."""
        with self.assertRaises(VerbError) as cm:
            plan_mongo_aggregate(
                investigation_id="inv-20261012-001",
                primary_datasource_id="mongo-report-db",
                datasource_id="mongo-report-db-ro",
                source_log_id="action-2026.10.12-abc123",
                database="report_db",
                collection="orders",
                pipeline=[],
            )
        self.assertEqual(cm.exception.code, "INPUT_INVALID")

    def test_plan_mongo_aggregate_with_optional_fields(self):
        """Test MongoDB aggregate query plan with optional fields."""
        result = plan_mongo_aggregate(
            investigation_id="inv-20261012-001",
            primary_datasource_id="mongo-report-db",
            datasource_id="mongo-report-db-ro",
            source_log_id="action-2026.10.12-abc123",
            database="report_db",
            collection="orders",
            pipeline=[{"$match": {}}],
            timeout_ms=10000,
            max_rows=50,
        )

        self.assertEqual(result["timeout_ms"], 10000)
        self.assertEqual(result["max_rows"], 50)


class TestPlanMongoFind(unittest.TestCase):
    """Test MongoDB find query request planning."""

    def test_plan_mongo_find_minimal(self):
        """Test minimal MongoDB find query plan."""
        result = plan_mongo_find(
            investigation_id="inv-20261012-001",
            primary_datasource_id="mongo-report-db",
            datasource_id="mongo-report-db-ro",
            source_log_id="action-2026.10.12-abc123",
            database="report_db",
            collection="orders",
            filter={"merchant_id": "d5673e51-9e7b-4e64-957d-767b67df8db7"},
        )

        self.assertEqual(result["investigation_id"], "inv-20261012-001")
        self.assertEqual(result["primary_datasource_id"], "mongo-report-db")
        self.assertEqual(result["datasource_id"], "mongo-report-db-ro")
        self.assertEqual(result["source_log_id"], "action-2026.10.12-abc123")
        self.assertEqual(result["database"], "report_db")
        self.assertEqual(result["collection"], "orders")
        self.assertEqual(result["filter"]["merchant_id"], "d5673e51-9e7b-4e64-957d-767b67df8db7")

    def test_plan_mongo_find_with_projection_and_sort(self):
        """Test MongoDB find query plan with projection and sort."""
        result = plan_mongo_find(
            investigation_id="inv-20261012-001",
            primary_datasource_id="mongo-report-db",
            datasource_id="mongo-report-db-ro",
            source_log_id="action-2026.10.12-abc123",
            database="report_db",
            collection="orders",
            filter={},
            projection={"_id": 0, "merchant_id": 1},
            sort={"created_at": -1},
            max_rows=10,
        )

        self.assertEqual(result["projection"]["_id"], 0)
        self.assertEqual(result["projection"]["merchant_id"], 1)
        self.assertEqual(result["sort"]["created_at"], -1)
        self.assertEqual(result["max_rows"], 10)

    def test_plan_mongo_find_requires_filter(self):
        """Test that filter must be a dict."""
        with self.assertRaises(VerbError) as cm:
            plan_mongo_find(
                investigation_id="inv-20261012-001",
                primary_datasource_id="mongo-report-db",
                datasource_id="mongo-report-db-ro",
                source_log_id="action-2026.10.12-abc123",
                database="report_db",
                collection="orders",
                filter="not a dict",
            )
        self.assertEqual(cm.exception.code, "INPUT_INVALID")


class TestRequestFormat(unittest.TestCase):
    """Test that generated requests match the expected format."""

    def test_sql_request_format(self):
        """Test that SQL request matches contract."""
        result = plan_sql(
            investigation_id="inv-20261012-001",
            primary_datasource_id="mysql-report-db",
            datasource_id="mysql-report-db-ro",
            source_log_id="action-2026.10.12-abc123",
            sql="SELECT 1",
        )

        # Verify JSON serializable
        json_str = json.dumps(result, ensure_ascii=False)
        self.assertIsInstance(json_str, str)

        # Verify required fields present
        self.assertIn("investigation_id", result)
        self.assertIn("primary_datasource_id", result)
        self.assertIn("datasource_id", result)
        self.assertIn("source_log_id", result)
        self.assertIn("sql", result)

    def test_mongo_request_format(self):
        """Test that MongoDB request matches contract."""
        result = plan_mongo_find(
            investigation_id="inv-20261012-001",
            primary_datasource_id="mongo-report-db",
            datasource_id="mongo-report-db-ro",
            source_log_id="action-2026.10.12-abc123",
            database="report_db",
            collection="orders",
            filter={"status": "pending"},
        )

        # Verify JSON serializable
        json_str = json.dumps(result, ensure_ascii=False)
        self.assertIsInstance(json_str, str)

        # Verify required fields present
        self.assertIn("investigation_id", result)
        self.assertIn("primary_datasource_id", result)
        self.assertIn("datasource_id", result)
        self.assertIn("source_log_id", result)
        self.assertIn("database", result)
        self.assertIn("collection", result)
        self.assertIn("filter", result)


if __name__ == "__main__":
    unittest.main()
