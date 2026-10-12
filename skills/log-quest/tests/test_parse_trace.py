"""Tests for trace content parsing.

The shipped example (``examples/input-error-log.json``) is the regression
fixture. Its companion specs in ``references/`` and ``log-structure-analysis.md``
were both wrong about it - see the module docstring in parse_trace.py - so these
tests assert against the data, and one test deliberately demonstrates the old
regex failing.
"""

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from _lib import parse_trace

EXAMPLES = Path(__file__).parent.parent / "examples"

#: A trace carrying every section the docs describe. Used to prove the parser
#: reports zero missing fields when the log is actually complete - the shipped
#: example is abbreviated and legitimately lacks several.
COMPLETE_CONTENT = "\n".join([
    "00:00.000011812 c.f.i.log.ActionLog - === http begin ===",
    "00:00.000013135 c.f.i.log.ActionLog - id=A1258818F02B8859C9E8",
    "00:00.000025759 c.f.i.log.ActionLog - date=2026-10-10T11:17:18.704896811Z",
    "00:00.000026330 c.f.i.log.ActionLog - thread=http-handler-5",
    "00:00.000036509 c.f.i.web.HTTPHandler - httpDelay=182893",
    "00:00.000049724 c.f.i.w.request.RequestParser - [request] method=PUT, "
    "requestURL=https://report-service/bo/report/ads/campaign/summary",
    "00:00.000054974 c.f.i.w.request.RequestParser - [request:header] "
    "accept=application/json",
    "00:00.000077346 c.f.i.w.request.RequestParser - [request:header] "
    "correlation-id=A1258818EADBFBE7C5BC",
    "00:00.000104898 c.f.i.w.request.RequestParser - [request] "
    'body={"start_date":"2026-07-09","merchant_id":"d5673e51-9e7b-4e64-957d-767b67df8db7"}',
    "00:00.000119155 c.f.i.w.route.Route - pathPattern=/bo/report/ads/campaign/summary",
    "00:00.000122061 c.f.i.log.ActionLog - action=api:put:/bo/report/ads/campaign/summary",
    "00:00.000123233 c.f.i.web.HTTPHandler - "
    "controller=app.report.web.BOReportWebServiceImpl.getAdsCampaignSummary",
    "00:00.000425264 c.f.i.log.ActionLog - "
    "[context] merchant_id=d5673e51-9e7b-4e64-957d-767b67df8db7",
    "00:00.004898034 c.f.i.db.DatabaseImpl - selectOne, sql=SELECT COUNT(*) AS n, "
    "COUNT(DISTINCT customer_id) AS c FROM ads_campaign_customers WHERE merchant_id = ? "
    "AND channel IN (?, ?) , params=[d5673e51-9e7b-4e64-957d-767b67df8db7, EMAIL, MOBILE_APP], "
    "returnedRows=0, elapsed=4309781",
    "00:00.004912411 ERROR c.f.i.log.LogManager - [core.framework.db.UncheckedSQLException] "
    "Unknown column 'channel' in 'where clause', sqlState=42S22, errorCode=1054",
    "core.framework.db.UncheckedSQLException: Unknown column 'channel' in 'where clause'",
    "\tat core.framework.internal.db.DatabaseOperation.selectOne(DatabaseOperation.java:93)",
    "Caused by: java.sql.SQLSyntaxErrorException: Unknown column 'channel' in 'where clause'",
    "\tat com.mysql.cj.jdbc.exceptions.SQLError.createSQLException(SQLError.java:103)",
    "00:00.005578651 c.f.i.w.response.ResponseHandler - [response] statusCode=500",
    "00:00.005585334 c.f.i.w.response.ResponseHandler - [response:header] "
    "Content-Type=application/json",
    '00:00.005654795 c.f.i.w.response.BeanBody - [response] body={"id":"A1258818F02B8859C9E8"}',
    "00:00.005746619 c.f.i.log.ActionLog - elapsed=5745546",
    "00:00.005747450 c.f.i.log.ActionLog - === http end ===",
])


def load_example_trace():
    return json.loads((EXAMPLES / "input-error-log.json").read_text(encoding="utf-8"))


class TestAgainstShippedExample(unittest.TestCase):
    """The example is the authority; the specs around it were not."""

    @classmethod
    def setUpClass(cls):
        cls.parsed = parse_trace.parse_document(load_example_trace()["trace_log"])

    def test_request_id_is_the_request_id(self):
        self.assertEqual(self.parsed["request_id"], "A1258818F02B8859C9E8")

    def test_the_documented_regex_is_ambiguous(self):
        """Demonstrates the bug this parser fixes.

        references/log-field-schema.md:366 prescribes ``id=([A-F0-9]+)``.
        Against the real log it matches three lines - two of which are request
        *headers* - so which id you get depends purely on line order. Here the
        request-id line happens to come first and the naive pattern gets the
        right answer by luck; TestIdAmbiguity shows what happens when it does
        not.
        """
        content = load_example_trace()["trace_log"]["_source"]["content"]
        matches = re.findall(r"id=([A-F0-9]+)", content)

        self.assertEqual(len(matches), 3)
        self.assertEqual(matches, [
            "A1258818F02B8859C9E8",     # the actual request id
            "A1258818EADBFBE7C5BC",     # [request:header] correlation-id=
            "A1258818EADBFBE7C5BC",     # [request:header] ref-id=
        ])
        header_hits = [m for m in matches if m != self.parsed["request_id"]]
        self.assertEqual(len(header_hits), 2)

    def test_the_documented_exception_regex_does_not_match_the_real_line(self):
        """The other confirmed spec/data disagreement.

        log-field-schema.md:368 requires ``ERROR [`` adjacent; the real line has
        the logger name in between.
        """
        content = load_example_trace()["trace_log"]["_source"]["content"]
        documented = re.compile(
            r"ERROR \[(.+?)\] (.+), sqlState=(\w+), errorCode=(\d+)")
        self.assertIsNone(documented.search(content))
        self.assertIsNotNone(self.parsed["exception"])

    def test_correlation_and_ref_headers_are_read_as_headers(self):
        self.assertEqual(self.parsed["headers"]["correlation-id"],
                         "A1258818EADBFBE7C5BC")
        self.assertEqual(self.parsed["headers"]["ref-id"],
                         "A1258818EADBFBE7C5BC")

    def test_exception_is_fully_decomposed(self):
        exception = self.parsed["exception"]
        self.assertEqual(exception["type"], "core.framework.db.UncheckedSQLException")
        self.assertEqual(exception["message"], "Unknown column 'channel' in 'where clause'")
        self.assertEqual(exception["sql_state"], "42S22")
        self.assertEqual(exception["error_code"], 1054)

    def test_sql_keeps_commas_inside_the_statement(self):
        sql = self.parsed["sql_queries"][0]["sql"]
        self.assertIn("COUNT(*)", sql)
        self.assertIn("COUNT(DISTINCT customer_id)", sql)
        self.assertTrue(sql.endswith("AND channel IN (?, ?)"), sql)

    def test_sql_metadata(self):
        query = self.parsed["sql_queries"][0]
        self.assertEqual(query["operation"], "selectOne")
        self.assertEqual(query["returned_rows"], 0)
        self.assertEqual(query["elapsed_ns"], 4309781)

    def test_params_are_split_into_five_values(self):
        params = self.parsed["sql_queries"][0]["params"]
        self.assertEqual(len(params), 5)
        self.assertEqual(params[0], "d5673e51-9e7b-4e64-957d-767b67df8db7")
        self.assertEqual(params[-1], "MOBILE_APP")

    def test_response_status_and_elapsed(self):
        self.assertEqual(self.parsed["response"]["status_code"], 500)
        self.assertEqual(self.parsed["elapsed_ns"], 5745546)

    def test_every_entry_was_understood(self):
        self.assertEqual(self.parsed["unparsed_entry_count"], 0)

    def test_missing_fields_are_reported_not_invented(self):
        """The shipped example is abbreviated; the parser must say so."""
        self.assertIn("timestamp", self.parsed["fields_missing"])
        self.assertIsNone(self.parsed["timestamp"])
        self.assertTrue(any(w["code"] == "TRACE_FIELD_MISSING"
                            for w in self.parsed["warnings"]))

    def test_no_marker_warning_for_a_complete_example(self):
        codes = [w["code"] for w in self.parsed["warnings"]]
        self.assertNotIn("TRACE_MARKERS_ABSENT", codes)


class TestCompleteContent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parsed = parse_trace.parse_content(COMPLETE_CONTENT)

    def test_no_field_is_reported_missing(self):
        self.assertEqual(self.parsed["fields_missing"], [])

    def test_no_warnings_at_all(self):
        self.assertEqual(self.parsed["warnings"], [])

    def test_all_scalar_fields(self):
        self.assertEqual(self.parsed["request_id"], "A1258818F02B8859C9E8")
        self.assertEqual(self.parsed["timestamp"], "2026-10-10T11:17:18.704896811Z")
        self.assertEqual(self.parsed["thread"], "http-handler-5")
        self.assertEqual(self.parsed["http_delay"], 182893)
        self.assertEqual(self.parsed["method"], "PUT")
        self.assertEqual(self.parsed["action"], "api:put:/bo/report/ads/campaign/summary")
        self.assertEqual(self.parsed["path_pattern"], "/bo/report/ads/campaign/summary")
        self.assertEqual(
            self.parsed["controller"],
            "app.report.web.BOReportWebServiceImpl.getAdsCampaignSummary",
        )

    def test_request_body_is_decoded(self):
        self.assertEqual(self.parsed["request_body"]["start_date"], "2026-07-09")
        self.assertEqual(self.parsed["request_body"]["merchant_id"],
                         "d5673e51-9e7b-4e64-957d-767b67df8db7")

    def test_context_is_decoded(self):
        self.assertEqual(self.parsed["context"]["merchant_id"],
                         "d5673e51-9e7b-4e64-957d-767b67df8db7")

    def test_response_headers_and_body(self):
        self.assertEqual(self.parsed["response"]["headers"]["Content-Type"],
                         "application/json")
        self.assertEqual(self.parsed["response"]["body"]["id"],
                         "A1258818F02B8859C9E8")

    def test_stack_trace_is_captured(self):
        exception = self.parsed["exception"]
        self.assertIn("DatabaseOperation.selectOne", exception["stack_trace"])
        self.assertIn("Caused by:", exception["stack_trace"])

    def test_caused_by_types_are_extracted(self):
        self.assertEqual(self.parsed["exception"]["caused_by"],
                         ["java.sql.SQLSyntaxErrorException"])

    def test_entry_count_excludes_stack_frames(self):
        """24 lines, 4 of them stack continuation -> 20 timestamped entries."""
        self.assertEqual(len(COMPLETE_CONTENT.splitlines()), 24)
        self.assertEqual(self.parsed["entry_count"], 20)


class TestIdAmbiguity(unittest.TestCase):
    def test_header_seen_before_the_id_line_cannot_win(self):
        content = "\n".join([
            "00:00.000011812 c.f.i.log.ActionLog - === http begin ===",
            "00:00.000013000 c.f.i.w.request.RequestParser - "
            "[request:header] correlation-id=A1258818EADBFBE7C5BC",
            "00:00.000013135 c.f.i.log.ActionLog - id=A1258818F02B8859C9E8",
            "00:00.000013200 c.f.i.log.ActionLog - === http end ===",
        ])
        parsed = parse_trace.parse_content(content)
        self.assertEqual(parsed["request_id"], "A1258818F02B8859C9E8")
        self.assertEqual(parsed["headers"]["correlation-id"],
                         "A1258818EADBFBE7C5BC")

    def test_a_ref_id_header_alone_does_not_become_the_request_id(self):
        content = "00:00.000013000 c.f.i.w.request.RequestParser - [request:header] ref-id=DEADBEEF"
        parsed = parse_trace.parse_content(content)
        self.assertIsNone(parsed["request_id"])
        self.assertEqual(parsed["headers"]["ref-id"], "DEADBEEF")


class TestDegradedInput(unittest.TestCase):
    def test_empty_content_is_reported_not_crashed(self):
        parsed = parse_trace.parse_content("")
        self.assertEqual(parsed["entry_count"], 0)
        self.assertIn("TRACE_UNPARSEABLE",
                      [w["code"] for w in parsed["warnings"]])

    def test_missing_end_marker_is_flagged_as_possible_truncation(self):
        content = "\n".join([
            "00:00.000011812 c.f.i.log.ActionLog - === http begin ===",
            "00:00.000013135 c.f.i.log.ActionLog - id=A1258818F02B8859C9E8",
        ])
        parsed = parse_trace.parse_content(content)
        self.assertIn("TRACE_MARKERS_ABSENT",
                      [w["code"] for w in parsed["warnings"]])

    def test_non_json_body_is_kept_verbatim_with_a_warning(self):
        content = "\n".join([
            "00:00.000011812 c.f.i.log.ActionLog - === http begin ===",
            "00:00.000104898 c.f.i.w.request.RequestParser - [request] body=not json at all",
            "00:00.000013200 c.f.i.log.ActionLog - === http end ===",
        ])
        parsed = parse_trace.parse_content(content)
        self.assertEqual(parsed["request_body"], "not json at all")
        self.assertIn("TRACE_BODY_NOT_JSON",
                      [w["code"] for w in parsed["warnings"]])

    def test_unknown_lines_are_counted_not_silently_dropped(self):
        content = "\n".join([
            "00:00.000011812 c.f.i.log.ActionLog - === http begin ===",
            "00:00.000013135 c.f.i.something.NewThing - a format we have never seen",
            "00:00.000013200 c.f.i.log.ActionLog - === http end ===",
        ])
        parsed = parse_trace.parse_content(content)
        self.assertEqual(parsed["unparsed_entry_count"], 1)
        self.assertIn("TRACE_LINE_UNPARSED",
                      [w["code"] for w in parsed["warnings"]])

    def test_no_rows_sql_still_parses_the_statement(self):
        content = ("00:00.004898034 c.f.i.db.DatabaseImpl - selectList, "
                   "sql=SELECT id FROM orders WHERE merchant_id = ?, "
                   "params=[m1], returnedRows=0, elapsed=12")
        parsed = parse_trace.parse_content(content)
        self.assertEqual(parsed["sql_queries"][0]["returned_rows"], 0)
        self.assertEqual(parsed["sql_queries"][0]["params"], ["m1"])

    def test_empty_params_list(self):
        content = ("00:00.004898034 c.f.i.db.DatabaseImpl - selectOne, "
                   "sql=SELECT 1, params=[], returnedRows=1, elapsed=3")
        parsed = parse_trace.parse_content(content)
        self.assertEqual(parsed["sql_queries"][0]["params"], [])


class TestParseDocument(unittest.TestCase):
    def test_missing_id_in_content_falls_back_to_the_document_id(self):
        parsed = parse_trace.parse_document({
            "_id": "A1258818F02B8859C9E8",
            "_source": {"app": "report-service", "result": "ERROR", "content": "no id here"},
        })
        self.assertEqual(parsed["request_id"], "A1258818F02B8859C9E8")
        self.assertEqual(parsed["request_id_source"], "trace._id")

    def test_content_id_wins_over_document_id(self):
        parsed = parse_trace.parse_document({
            "_id": "OTHER",
            "_source": {"content": "00:00.000013135 c.f.i.log.ActionLog - id=AAAA1111"},
        })
        self.assertEqual(parsed["request_id"], "AAAA1111")
        self.assertEqual(parsed["request_id_source"], "content")

    def test_result_is_json_serialisable(self):
        parsed = parse_trace.parse_document(load_example_trace()["trace_log"])
        json.dumps(parsed, ensure_ascii=False)

    def test_output_carries_every_declared_field(self):
        parsed = parse_trace.parse_content("")
        for field in parse_trace.TRACE_FIELDS:
            self.assertIn(field, parsed, field)


if __name__ == "__main__":
    unittest.main()
