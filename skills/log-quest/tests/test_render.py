"""Tests for HTML report rendering."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from _lib import render


def minimal_report():
    """A report that passes all checks."""
    return {
        "investigation_id": "inv-20261012-001",
        "generated_at": "2026-10-12T09:30:00Z",
        "summary": {
            "symptom": "Service returning 500 errors",
            "impact": "Users unable to access reports",
            "conclusion": "Missing database column",
        },
        "root_cause": {
            "category": "data_error",
            "statement": "SQL query references non-existent column 'channel'",
            "confidence": "high",
            "confidence_reason": "Direct evidence from SQL error and database check",
            "evidence_ids": ["ev-log-001", "ev-sql-001"],
        },
        "timeline": [
            {
                "timestamp": "2026-10-12T09:00:00Z",
                "service": "report-service",
                "event": "Query executed",
                "log_id": "A1258818F02B8859C9E8",
                "event_kind": "failure",
            }
        ],
        "causal_chain": [
            {
                "step": 1,
                "description": "SQL query executed with column 'channel'",
                "evidence_ids": ["ev-log-001"],
            },
            {
                "step": 2,
                "description": "Database returned error: column does not exist",
                "evidence_ids": ["ev-sql-001"],
            },
        ],
        "log_evidence": [
            {
                "evidence_id": "ev-log-001",
                "log_id": "A1258818F02B8859C9E8",
                "timestamp": "2026-10-12T09:00:00Z",
                "service": "report-service",
                "level": "ERROR",
                "error_code": "UncheckedSQLException",
                "error_message": "Unknown column 'channel'",
                "stack_trace": "at line 123\nat line 456",
            }
        ],
        "database_checks": [
            {
                "evidence_id": "ev-sql-001",
                "query_id": "Q1",
                "datasource_id": "mysql-report-db",
                "purpose": "Verify column exists",
                "query": "SHOW COLUMNS FROM table LIKE 'channel'",
                "status": "no_rows",
                "row_count": 0,
                "interpretation": "Column 'channel' does not exist",
            }
        ],
        "counter_evidence": [
            {
                "title": "Alternative: column renamed",
                "description": "Column might have been renamed in migration",
            }
        ],
        "unresolved_questions": [
            "When was the column removed?",
            "Are other queries affected?",
        ],
        "limitations": {
            "log_search_status": "completed",
            "database_query_status": "completed",
            "time_range": "2026-10-12 09:00-10:00 UTC",
            "services": ["report-service"],
        },
        "evidence_index": [
            {"evidence_id": "ev-log-001", "type": "log", "source": "action-2026.10.12", "summary": "SQL error"},
            {"evidence_id": "ev-sql-001", "type": "sql", "source": "mysql-report-db", "summary": "Column check"},
        ],
    }


class TestEscape(unittest.TestCase):
    def test_escapes_html_entities(self):
        self.assertEqual(render.escape("<script>"), "&lt;script&gt;")

    def test_escapes_quotes(self):
        self.assertEqual(render.escape('"hello"'), "&quot;hello&quot;")

    def test_handles_none(self):
        self.assertEqual(render.escape(None), "")

    def test_handles_numbers(self):
        self.assertEqual(render.escape(123), "123")


class TestRenderReport(unittest.TestCase):
    def test_generates_html(self):
        report = minimal_report()
        html_output = render.render_report(report)
        self.assertIn("<!DOCTYPE html>", html_output)
        self.assertIn("<html", html_output)
        self.assertIn("</html>", html_output)

    def test_includes_csp_meta_tag(self):
        report = minimal_report()
        html_output = render.render_report(report)
        self.assertIn('Content-Security-Policy', html_output)
        self.assertIn("default-src 'none'", html_output)
        self.assertIn("script-src 'none'", html_output)

    def test_includes_embedded_css(self):
        report = minimal_report()
        html_output = render.render_report(report)
        self.assertIn("<style>", html_output)
        self.assertIn("</style>", html_output)
        self.assertIn("body {", html_output)

    def test_includes_all_sections(self):
        report = minimal_report()
        html_output = render.render_report(report)

        required_sections = [
            "Log Analysis Report",
            "Summary",
            "Root Cause",
            "Timeline",
            "Causal Chain",
            "Log Evidence",
            "Database Checks",
            "Counter Evidence",
            "Unresolved Questions",
            "Limitations",
            "Evidence Index",
        ]

        for section in required_sections:
            self.assertIn(section, html_output, f"Missing section: {section}")

    def test_escapes_dynamic_content(self):
        report = minimal_report()
        report["summary"]["symptom"] = "Error: <script>alert('xss')</script>"
        html_output = render.render_report(report)
        self.assertNotIn("<script>alert", html_output)
        self.assertIn("&lt;script&gt;", html_output)

    def test_renders_investigation_id(self):
        report = minimal_report()
        html_output = render.render_report(report)
        self.assertIn("inv-20261012-001", html_output)

    def test_renders_evidence_links(self):
        report = minimal_report()
        html_output = render.render_report(report)
        self.assertIn('href="#ev-log-001"', html_output)
        self.assertIn('id="ev-log-001"', html_output)

    def test_renders_stack_trace_in_details(self):
        report = minimal_report()
        html_output = render.render_report(report)
        self.assertIn("<details>", html_output)
        self.assertIn("<summary>Stack Trace</summary>", html_output)
        self.assertIn("at line 123", html_output)

    def test_renders_timeline_table(self):
        report = minimal_report()
        html_output = render.render_report(report)
        self.assertIn("<table>", html_output)
        self.assertIn("report-service", html_output)
        self.assertIn("Query executed", html_output)

    def test_renders_database_check_status_badge(self):
        report = minimal_report()
        html_output = render.render_report(report)
        self.assertIn("badge-no_rows", html_output)

    def test_renders_root_cause_confidence_badge(self):
        report = minimal_report()
        html_output = render.render_report(report)
        self.assertIn("badge-high", html_output)


class TestRenderHelpers(unittest.TestCase):
    def test_render_header(self):
        report = minimal_report()
        html_output = render.render_header(report)
        self.assertIn("Log Analysis Report", html_output)
        self.assertIn("inv-20261012-001", html_output)

    def test_render_summary(self):
        report = minimal_report()
        html_output = render.render_summary(report)
        self.assertIn("Summary", html_output)
        self.assertIn("Service returning 500 errors", html_output)

    def test_render_root_cause(self):
        report = minimal_report()
        html_output = render.render_root_cause(report)
        self.assertIn("Root Cause", html_output)
        self.assertIn("data_error", html_output)
        self.assertIn("high", html_output)

    def test_render_timeline_empty(self):
        report = minimal_report()
        report["timeline"] = []
        html_output = render.render_timeline(report)
        self.assertIn("No timeline entries", html_output)

    def test_render_causal_chain(self):
        report = minimal_report()
        html_output = render.render_causal_chain(report)
        self.assertIn("Causal Chain", html_output)
        self.assertIn("<ol>", html_output)
        self.assertIn("SQL query executed", html_output)

    def test_render_log_evidence_empty(self):
        report = minimal_report()
        report["log_evidence"] = []
        html_output = render.render_log_evidence(report)
        self.assertIn("No log evidence", html_output)

    def test_render_database_checks_empty(self):
        report = minimal_report()
        report["database_checks"] = []
        html_output = render.render_database_checks(report)
        self.assertIn("No database checks", html_output)

    def test_render_counter_evidence_empty(self):
        report = minimal_report()
        report["counter_evidence"] = []
        html_output = render.render_counter_evidence(report)
        self.assertIn("No counter evidence", html_output)

    def test_render_unresolved_empty(self):
        report = minimal_report()
        report["unresolved_questions"] = []
        html_output = render.render_unresolved(report)
        self.assertIn("No unresolved questions", html_output)

    def test_render_limitations_empty(self):
        report = minimal_report()
        report["limitations"] = {}
        html_output = render.render_limitations(report)
        self.assertIn("No limitations noted", html_output)

    def test_render_evidence_index_empty(self):
        report = minimal_report()
        report["evidence_index"] = []
        html_output = render.render_evidence_index(report)
        self.assertIn("No evidence", html_output)


class TestCss(unittest.TestCase):
    def test_css_includes_dark_mode(self):
        css = render.render_css()
        self.assertIn("prefers-color-scheme: dark", css)

    def test_css_includes_badge_styles(self):
        css = render.render_css()
        self.assertIn(".badge", css)
        self.assertIn(".badge-high", css)
        self.assertIn(".badge-error", css)

    def test_css_includes_evidence_card(self):
        css = render.render_css()
        self.assertIn(".evidence-card", css)


if __name__ == "__main__":
    unittest.main()
