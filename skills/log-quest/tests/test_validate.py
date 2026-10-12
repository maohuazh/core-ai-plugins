"""Tests for the lightweight schema validator.

Covers: required fields, enum values, patterns, nested objects/arrays.
Does not test format/oneOf/allOf - the schema does not use them.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from _lib import validate


def minimal_report():
    """A report-data.json that passes all checks."""
    return {
        "investigation_id": "inv-20261012-001",
        "generated_at": "2026-10-12T09:30:00Z",
        "summary": {
            "symptom": "error",
            "impact": "users",
            "time_range": {
                "from": "2026-10-12T09:00:00Z",
                "to": "2026-10-12T10:00:00Z"
            },
            "conclusion": "root cause"
        },
        "root_cause": {
            "category": "data_error",
            "statement": "missing column",
            "confidence": "high",
            "confidence_reason": "direct evidence",
            "evidence_ids": ["ev-log-001"]
        },
        "timeline": [{
            "timestamp": "2026-10-12T09:30:00Z",
            "service": "report-service",
            "event": "query failed",
            "log_id": "A1258818F02B8859C9E8",
            "event_kind": "failure"
        }],
        "causal_chain": [{
            "step": 1,
            "description": "missing column",
            "evidence_ids": ["ev-log-001"]
        }],
        "log_evidence": [{
            "evidence_id": "ev-log-001",
            "log_id": "A1258818F02B8859C9E8",
            "timestamp": "2026-10-12T09:30:00Z",
            "service": "report-service",
            "level": "ERROR",
            "error_code": "UncheckedSQLException",
            "error_message": "Unknown column 'channel'"
        }],
        "database_checks": [{
            "evidence_id": "ev-sql-001",
            "query_id": "Q1",
            "datasource_id": "mysql-report-db",
            "purpose": "verify column",
            "query": "SHOW COLUMNS",
            "status": "no_rows"
        }],
        "counter_evidence": [{
            "title": "alternative",
            "description": "none"
        }],
        "unresolved_questions": ["none"],
        "limitations": {
            "time_range": "1 hour",
            "services": ["report-service"],
            "log_search_status": "completed",
            "database_query_status": "completed"
        },
        "evidence_index": [{
            "evidence_id": "ev-log-001",
            "type": "log",
            "source": "action-2026.10.12",
            "summary": "query failed"
        }]
    }


class TestHappyPath(unittest.TestCase):
    def test_minimal_report_is_valid(self):
        problems = validate.validate_report(minimal_report())
        self.assertEqual(problems, [])


class TestRequired(unittest.TestCase):
    def test_missing_required_field(self):
        report = minimal_report()
        del report["investigation_id"]
        problems = validate.validate_report(report)
        self.assertTrue(any("investigation_id" in p["path"] and "missing" in p["message"]
                            for p in problems))

    def test_missing_nested_required_field(self):
        report = minimal_report()
        del report["root_cause"]["category"]
        problems = validate.validate_report(report)
        self.assertTrue(any("root_cause.category" in p["path"] for p in problems))


class TestEnum(unittest.TestCase):
    def test_unknown_root_cause_category(self):
        report = minimal_report()
        report["root_cause"]["category"] = "nonsense"
        problems = validate.validate_report(report)
        self.assertTrue(any("enum" in p["message"] for p in problems))

    def test_unknown_confidence(self):
        report = minimal_report()
        report["root_cause"]["confidence"] = "maybe"
        problems = validate.validate_report(report)
        self.assertTrue(any("enum" in p["message"] for p in problems))

    def test_unknown_status_in_database_checks(self):
        report = minimal_report()
        report["database_checks"][0]["status"] = "partial"  # not a query status
        problems = validate.validate_report(report)
        self.assertTrue(any("enum" in p["message"] for p in problems))


class TestPattern(unittest.TestCase):
    def test_pattern_check_does_not_crash_when_absent(self):
        """report-data.schema.json has no pattern fields; validator must not fail."""
        report = minimal_report()
        # investigation_id is a string; no pattern to violate
        report["investigation_id"] = "any-string"
        problems = validate.validate_report(report)
        # Should not produce pattern-related problems
        self.assertFalse(any("pattern" in p["message"] for p in problems))


class TestType(unittest.TestCase):
    def test_wrong_type_string_instead_of_object(self):
        report = minimal_report()
        report["root_cause"] = "a string"
        problems = validate.validate_report(report)
        self.assertTrue(any("type" in p["message"] for p in problems))

    def test_wrong_type_integer_instead_of_string(self):
        report = minimal_report()
        report["investigation_id"] = 123
        problems = validate.validate_report(report)
        self.assertTrue(any("type" in p["message"] for p in problems))


class TestArray(unittest.TestCase):
    def test_array_items_are_validated(self):
        report = minimal_report()
        report["timeline"][0]["event_kind"] = "bogus"
        problems = validate.validate_report(report)
        self.assertTrue(any("timeline[0].event_kind" in p["path"] for p in problems))

    def test_array_type_mismatch(self):
        report = minimal_report()
        report["timeline"] = "not an array"
        problems = validate.validate_report(report)
        self.assertTrue(any("timeline" in p["path"] and "type" in p["message"]
                            for p in problems))


class TestSchemaDrift(unittest.TestCase):
    def test_validator_uses_the_current_schema(self):
        """The schema has enums; if they drift from contract.py, this test fails."""
        report = minimal_report()
        # Try every valid root_cause.category; all should pass.
        for category in ["data_error", "logic_error", "flow_error", "network_error",
                         "resource_error", "config_permission_error", "unknown"]:
            report["root_cause"]["category"] = category
            problems = validate.validate_report(report)
            self.assertFalse(any("root_cause.category" in p["path"] for p in problems),
                             f"{category} should be valid")


class TestSerialisation(unittest.TestCase):
    def test_problems_are_json_serialisable(self):
        report = minimal_report()
        del report["investigation_id"]
        problems = validate.validate_report(report)
        json.dumps(problems, ensure_ascii=False)


if __name__ == "__main__":
    unittest.main()
