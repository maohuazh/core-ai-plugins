"""Tests for the stage J review checks."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from _lib import review


def minimal_report():
    """A report that passes all checks."""
    return {
        "scope": {"primary_datasource_id": "mysql-report-db"},
        "root_cause": {
            "evidence_ids": ["ev-log-001"]
        },
        "hypotheses": [{
            "hypothesis_id": "H-DATA-001",
            "statement": "SQL error",
            "confidence": "high",
            "supporting_evidence": ["ev-log-001", "ev-sql-001"],
            "counter_evidence": ["ev-log-002"],
        }],
        "database_checks": [{
            "evidence_id": "ev-sql-001",
            "datasource_id": "mysql-report-db",
            "status": "no_rows",
            "truncated": False,
        }],
        "evidence_index": [
            {"evidence_id": "ev-log-001", "type": "log"},
            {"evidence_id": "ev-log-002", "type": "log"},
            {"evidence_id": "ev-sql-001", "type": "sql"},
        ],
        "limitations": {
            "log_search_status": "completed",
            "database_query_status": "completed",
        },
        "unresolved_questions": ["What was the deployment timeline?"],
        "log_evidence": [{
            "evidence_id": "ev-log-001",
            "error_message": "Unknown column 'channel'",
            "stack_trace": "at line 123",
        }],
    }


class TestAllEvidenceCited(unittest.TestCase):
    def test_passes_when_all_cited(self):
        report = minimal_report()
        findings = review.check_all_evidence_cited(report)
        self.assertEqual(findings, [])

    def test_finds_orphaned_evidence(self):
        report = minimal_report()
        report["evidence_index"].append({"evidence_id": "ev-sql-002", "type": "sql"})
        findings = review.check_all_evidence_cited(report)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["evidence_id"], "ev-sql-002")


class TestNoBrokenReferences(unittest.TestCase):
    def test_passes_when_all_references_valid(self):
        report = minimal_report()
        findings = review.check_no_broken_references(report)
        self.assertEqual(findings, [])

    def test_finds_broken_reference_in_hypothesis(self):
        report = minimal_report()
        report["hypotheses"][0]["supporting_evidence"].append("ev-nonexistent")
        findings = review.check_no_broken_references(report)
        self.assertEqual(len(findings), 1)
        self.assertIn("ev-nonexistent", findings[0]["message"])

    def test_finds_broken_reference_in_root_cause(self):
        report = minimal_report()
        report["root_cause"]["evidence_ids"].append("ev-missing")
        findings = review.check_no_broken_references(report)
        self.assertEqual(len(findings), 1)


class TestNoRowsNotTreatedAsAbsence(unittest.TestCase):
    def test_passes_when_no_rows_not_misused(self):
        report = minimal_report()
        findings = review.check_no_rows_not_treated_as_absence(report)
        self.assertEqual(findings, [])

    def test_finds_misuse_of_no_rows(self):
        report = minimal_report()
        report["hypotheses"][0]["statement"] = "The data does not exist in the database"
        findings = review.check_no_rows_not_treated_as_absence(report)
        self.assertEqual(len(findings), 1)
        self.assertIn("ev-sql-001", findings[0]["evidence_ids"])


class TestFailureStatusesNotTreatedAsSuccess(unittest.TestCase):
    def test_passes_when_failed_not_cited(self):
        report = minimal_report()
        findings = review.check_failure_statuses_not_treated_as_success(report)
        self.assertEqual(findings, [])

    def test_finds_failed_evidence_cited(self):
        report = minimal_report()
        report["database_checks"][0]["status"] = "denied"
        findings = review.check_failure_statuses_not_treated_as_success(report)
        self.assertEqual(len(findings), 1)
        self.assertIn("ev-sql-001", findings[0]["evidence_ids"])


class TestPartialAndTruncatedDisclosed(unittest.TestCase):
    def test_passes_when_no_truncation(self):
        report = minimal_report()
        findings = review.check_partial_and_truncated_disclosed(report)
        self.assertEqual(findings, [])

    def test_finds_undisclosed_truncation(self):
        report = minimal_report()
        report["database_checks"][0]["truncated"] = True
        findings = review.check_partial_and_truncated_disclosed(report)
        self.assertEqual(len(findings), 1)

    def test_passes_when_truncation_mentioned_in_limitations(self):
        report = minimal_report()
        report["database_checks"][0]["truncated"] = True
        report["limitations"]["note"] = "Some results were truncated"
        findings = review.check_partial_and_truncated_disclosed(report)
        self.assertEqual(findings, [])


class TestPrimaryDatasourceNotTreatedAsAuthorization(unittest.TestCase):
    def test_passes_when_primary_queried(self):
        report = minimal_report()
        findings = review.check_primary_datasource_not_treated_as_authorization(report)
        self.assertEqual(findings, [])

    def test_finds_primary_not_queried(self):
        report = minimal_report()
        report["database_checks"][0]["datasource_id"] = "mysql-other-db"
        findings = review.check_primary_datasource_not_treated_as_authorization(report)
        self.assertEqual(len(findings), 1)
        self.assertIn("mysql-other-db", findings[0]["message"])


class TestNoEvidenceWithoutCounter(unittest.TestCase):
    def test_passes_when_counter_present(self):
        report = minimal_report()
        findings = review.check_no_evidence_without_counter(report)
        self.assertEqual(findings, [])

    def test_finds_high_confidence_without_counter(self):
        report = minimal_report()
        report["hypotheses"][0]["counter_evidence"] = []
        findings = review.check_no_evidence_without_counter(report)
        self.assertEqual(len(findings), 1)

    def test_passes_when_confidence_not_high(self):
        report = minimal_report()
        report["hypotheses"][0]["confidence"] = "medium"
        report["hypotheses"][0]["counter_evidence"] = []
        findings = review.check_no_evidence_without_counter(report)
        self.assertEqual(findings, [])


class TestNoSensitiveFieldsLeaked(unittest.TestCase):
    def test_passes_when_no_secrets(self):
        report = minimal_report()
        findings = review.check_no_sensitive_fields_leaked(report)
        self.assertEqual(findings, [])

    def test_finds_password(self):
        report = minimal_report()
        report["unresolved_questions"].append("What is the password=hunter2?")
        findings = review.check_no_sensitive_fields_leaked(report)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["rule"], "inline_secret")


class TestNoWriteOperationsProposed(unittest.TestCase):
    def test_passes_when_no_writes(self):
        report = minimal_report()
        findings = review.check_no_write_operations_proposed(report)
        self.assertEqual(findings, [])

    def test_finds_insert_proposal(self):
        report = minimal_report()
        report["unresolved_questions"].append("Should we insert a migration?")
        findings = review.check_no_write_operations_proposed(report)
        self.assertEqual(len(findings), 1)

    def test_finds_delete_proposal(self):
        report = minimal_report()
        report["unresolved_questions"].append("Delete the old records?")
        findings = review.check_no_write_operations_proposed(report)
        self.assertEqual(len(findings), 1)


class TestHtmlEscaped(unittest.TestCase):
    def test_passes_when_not_pre_escaped(self):
        report = minimal_report()
        findings = review.check_html_escaped(report)
        self.assertEqual(findings, [])

    def test_finds_pre_escaped_content(self):
        report = minimal_report()
        report["log_evidence"][0]["error_message"] = "Error: &lt;script&gt;"
        findings = review.check_html_escaped(report)
        self.assertEqual(len(findings), 1)


class TestRunAllChecks(unittest.TestCase):
    def test_returns_combined_findings(self):
        report = minimal_report()
        # Introduce multiple violations
        report["evidence_index"].append({"evidence_id": "ev-orphan", "type": "log"})
        report["hypotheses"][0]["supporting_evidence"].append("ev-broken")
        report["hypotheses"][0]["counter_evidence"] = []
        findings = review.run_all_checks(report)
        self.assertGreater(len(findings), 1)
        checks = {f["check"] for f in findings}
        self.assertIn("all_evidence_cited", checks)
        self.assertIn("no_broken_references", checks)
        self.assertIn("no_evidence_without_counter", checks)


class TestSummarise(unittest.TestCase):
    def test_groups_by_check(self):
        findings = [
            {"check": "check_a", "message": "1"},
            {"check": "check_a", "message": "2"},
            {"check": "check_b", "message": "3"},
        ]
        summary = review.summarise(findings)
        self.assertEqual(summary["total"], 3)
        self.assertEqual(summary["by_check"], {"check_a": 2, "check_b": 1})
        self.assertEqual(len(summary["findings"]), 3)


if __name__ == "__main__":
    unittest.main()
