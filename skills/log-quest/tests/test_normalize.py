"""Tests for response normalization.

The behaviours that matter here are the ones the evidence rules rest on:
telling "matched nothing" apart from "never ran", and never letting a failed
query read as a successful one.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from _lib import contract, normalize


def es_response(*, hits=(), total=0, relation="eq", timed_out=False,
                failed_shards=0, total_shards=5, took=3):
    return {
        "took": took,
        "timed_out": timed_out,
        "_shards": {
            "total": total_shards,
            "successful": total_shards - failed_shards,
            "skipped": 0,
            "failed": failed_shards,
        },
        "hits": {
            "total": {"value": total, "relation": relation},
            "hits": list(hits),
        },
    }


def hit(doc_id="A1", index="action-2026.10.10", source=None):
    return {"_index": index, "_id": doc_id, "_score": 1.0,
            "_source": source if source is not None else {"id": doc_id}}


def db_response(**overrides):
    payload = {
        "request_id": "req-1",
        "investigation_id": "inv-20261012-001",
        "primary_datasource_id": "mysql-report-db",
        "datasource_id": "mysql-report-db-ro",
        "datasource_role": "replica",
        "query_type": "sql",
        "status": "completed",
        "columns": ["id"],
        "rows": [{"id": 1}],
        "row_count": 1,
        "truncated": False,
        "execution_ms": 12,
        "evidence_id": "9f8e7d6c-5b4a-3210-fedc-ba9876543210",
        "warnings": [],
        "error": None,
    }
    payload.update(overrides)
    return payload


def codes(result):
    return [w["code"] for w in result["warnings"]]


class TestEsHappyPath(unittest.TestCase):
    def test_hits_give_completed(self):
        result = normalize.normalize_es_response(es_response(hits=[hit()], total=1))
        self.assertEqual(result["status"], "completed")
        self.assertTrue(result["did_run"])
        self.assertFalse(result["truncated"])

    def test_hit_is_flattened(self):
        result = normalize.normalize_es_response(
            es_response(hits=[hit(source={"id": "A1", "app": "report-service"})], total=1))
        self.assertEqual(result["hits"][0]["id"], "A1")
        self.assertEqual(result["hits"][0]["index"], "action-2026.10.10")
        self.assertEqual(result["hits"][0]["source"]["app"], "report-service")

    def test_shards_are_summarised(self):
        result = normalize.normalize_es_response(es_response(hits=[hit()], total=1))
        self.assertEqual(result["shards"],
                         {"total": 5, "successful": 5, "failed": 0, "skipped": 0})


class TestEsNoRows(unittest.TestCase):
    def test_zero_hits_is_no_rows_not_completed(self):
        result = normalize.normalize_es_response(es_response(hits=[], total=0))
        self.assertEqual(result["status"], "no_rows")
        self.assertTrue(result["did_run"])

    def test_no_rows_carries_the_absence_warning(self):
        """The single most misread status in the skill."""
        result = normalize.normalize_es_response(es_response(hits=[], total=0))
        self.assertIn("NO_ROWS_IS_NOT_ABSENCE", codes(result))

    def test_no_rows_is_never_reported_as_a_failure(self):
        result = normalize.normalize_es_response(es_response(hits=[], total=0))
        self.assertNotIn(result["status"], contract.QUERY_STATUS_DID_NOT_RUN)


class TestEsFailures(unittest.TestCase):
    def test_transport_error_is_unavailable(self):
        result = normalize.normalize_es_response(
            None, transport_error="Connection refused")
        self.assertEqual(result["status"], "unavailable")
        self.assertFalse(result["did_run"])
        self.assertIn("ES_UNAVAILABLE", codes(result))

    def test_timeout_is_its_own_status(self):
        result = normalize.normalize_es_response(es_response(timed_out=True))
        self.assertEqual(result["status"], "timeout")
        self.assertFalse(result["did_run"])
        self.assertIn("ES_TIMED_OUT", codes(result))

    def test_timeout_is_never_read_as_no_rows(self):
        result = normalize.normalize_es_response(es_response(timed_out=True))
        self.assertNotEqual(result["status"], "no_rows")

    def test_shard_failure_is_truncated_not_no_rows(self):
        result = normalize.normalize_es_response(
            es_response(hits=[hit()], total=1, failed_shards=2))
        self.assertEqual(result["status"], "truncated")
        self.assertTrue(result["truncated"])
        self.assertIn("ES_SHARD_FAILURE", codes(result))

    def test_shard_failure_keeps_the_hits_it_did_get(self):
        result = normalize.normalize_es_response(
            es_response(hits=[hit("A1"), hit("A2")], total=2, failed_shards=1))
        self.assertEqual(len(result["hits"]), 2)

    def test_shard_failure_names_the_cause_not_a_row_limit(self):
        result = normalize.normalize_es_response(
            es_response(hits=[hit()], total=1, failed_shards=1))
        message = next(w["message"] for w in result["warnings"]
                       if w["code"] == "ES_SHARD_FAILURE")
        self.assertIn("shards failed", message)

    def test_error_body_is_not_reported_as_zero_hits(self):
        result = normalize.normalize_es_response(
            {"error": {"reason": "index_not_found_exception"}}, http_status=404)
        self.assertEqual(result["status"], "failed")
        self.assertNotEqual(result["status"], "no_rows")
        self.assertIn("ES_ERROR_BODY", codes(result))

    def test_http_401_is_denied(self):
        result = normalize.normalize_es_response({"error": {"reason": "unauthorized"}},
                                                 http_status=401)
        self.assertEqual(result["status"], "denied")

    def test_http_503_is_unavailable(self):
        result = normalize.normalize_es_response({"error": {"reason": "no shard"}},
                                                 http_status=503)
        self.assertEqual(result["status"], "unavailable")

    def test_empty_body_is_failed(self):
        result = normalize.normalize_es_response(None)
        self.assertEqual(result["status"], "failed")
        self.assertIn("ES_EMPTY_RESPONSE", codes(result))


class TestEsTruncation(unittest.TestCase):
    def test_total_relation_gte_marks_truncated(self):
        result = normalize.normalize_es_response(
            es_response(hits=[hit()], total=10000, relation="gte"))
        self.assertEqual(result["status"], "truncated")
        self.assertTrue(result["truncated"])
        self.assertIn("ES_TOTAL_IS_A_LOWER_BOUND", codes(result))

    def test_es6_bare_integer_total(self):
        payload = es_response(hits=[hit()], total=1)
        payload["hits"]["total"] = 1  # pre-7.x shape
        result = normalize.normalize_es_response(payload)
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["total_relation"], "eq")
        self.assertEqual(result["status"], "completed")


class TestExtractLogIds(unittest.TestCase):
    def test_ids_in_hit_order(self):
        result = normalize.normalize_es_response(
            es_response(hits=[hit("A1"), hit("A2"), hit("A3")], total=3))
        self.assertEqual(normalize.extract_log_ids(result), ["A1", "A2", "A3"])

    def test_hits_without_ids_are_skipped(self):
        result = normalize.normalize_es_response(
            es_response(hits=[hit("A1"), {"_id": None}], total=2))
        self.assertEqual(normalize.extract_log_ids(result), ["A1"])


class TestDbHappyPath(unittest.TestCase):
    def test_completed(self):
        result = normalize.normalize_db_response(db_response())
        self.assertEqual(result["status"], "completed")
        self.assertTrue(result["did_run"])
        self.assertEqual(result["rows"], [{"id": 1}])

    def test_fields_are_carried_through(self):
        result = normalize.normalize_db_response(db_response())
        self.assertEqual(result["datasource_role"], "replica")
        self.assertEqual(result["query_type"], "sql")
        self.assertEqual(result["execution_ms"], 12)

    def test_server_evidence_id_is_opaque(self):
        """DIV-07: the server emits a raw UUID; never parse it, never reuse it."""
        result = normalize.normalize_db_response(db_response())
        self.assertEqual(result["evidence_id"],
                         "9f8e7d6c-5b4a-3210-fedc-ba9876543210")

    def test_unread_fields_are_absent_from_the_result(self):
        """query_summary / freshness_hint do not exist in the real DTO."""
        result = normalize.normalize_db_response(db_response())
        self.assertNotIn("query_summary", result)
        self.assertNotIn("freshness_hint", result)


class TestDbStatuses(unittest.TestCase):
    def test_no_rows_is_success_with_an_absence_warning(self):
        result = normalize.normalize_db_response(
            db_response(status="no_rows", rows=[], row_count=0))
        self.assertEqual(result["status"], "no_rows")
        self.assertTrue(result["did_run"])
        self.assertIn("NO_ROWS_IS_NOT_ABSENCE", codes(result))

    def test_denied_did_not_run(self):
        result = normalize.normalize_db_response(db_response(
            status="denied", rows=[],
            error={"code": "POLICY_VIOLATION", "message": "read-only", "retryable": False}))
        self.assertFalse(result["did_run"])
        self.assertEqual(result["error"]["code"], "POLICY_VIOLATION")

    def test_truncated_keeps_succeeded_but_warns(self):
        result = normalize.normalize_db_response(
            db_response(truncated=True, row_count=500))
        self.assertTrue(result["truncated"])
        self.assertIn("DB_RESULT_TRUNCATED", codes(result))
        self.assertTrue(result["did_run"])

    def test_unknown_status_degrades_to_failed_not_completed(self):
        result = normalize.normalize_db_response(db_response(status="partial"))
        self.assertEqual(result["status"], contract.QUERY_STATUS_FALLBACK)
        self.assertFalse(result["did_run"])
        self.assertIn("STATUS_UNKNOWN", codes(result))

    def test_missing_status_degrades_to_failed(self):
        result = normalize.normalize_db_response(db_response(status=None))
        self.assertEqual(result["status"], "failed")
        self.assertIn("STATUS_MISSING", codes(result))

    def test_failure_without_an_error_code_is_flagged(self):
        result = normalize.normalize_db_response(db_response(status="timeout"))
        self.assertIn("DB_FAILED_WITHOUT_CODE", codes(result))

    def test_documented_but_unemitted_code_is_contract_drift(self):
        result = normalize.normalize_db_response(db_response(
            status="failed",
            error={"code": "QUERY_TIMEOUT", "message": "timed out", "retryable": True}))
        self.assertIn("CONTRACT_DRIFT", codes(result))
        self.assertEqual(result["error"]["code"], "QUERY_TIMEOUT")

    def test_server_warnings_are_preserved(self):
        result = normalize.normalize_db_response(
            db_response(warnings=["row limit applied"]))
        self.assertIn("DB_SERVER_WARNING", codes(result))

    def test_transport_error_is_unavailable(self):
        result = normalize.normalize_db_response(
            None, transport_error="connection refused")
        self.assertEqual(result["status"], "unavailable")
        self.assertIn("DB_UNAVAILABLE", codes(result))

    def test_http_status_is_recorded_but_does_not_decide(self):
        """DIV-06: the controller ignores httpStatus, so neither do we."""
        result = normalize.normalize_db_response(
            db_response(status="completed"), http_status=500)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["http_status"], 500)

    def test_every_status_maps_into_the_contract_vocabulary(self):
        for raw in list(contract.QUERY_STATUS) + ["partial", None, "OK", 0]:
            result = normalize.normalize_db_response(db_response(status=raw))
            self.assertIn(result["status"], contract.QUERY_STATUS, raw)


class TestDatasourceFreshness(unittest.TestCase):
    def test_replica_may_be_stale(self):
        freshness = normalize.datasource_freshness("replica")
        self.assertTrue(freshness["may_be_stale"])
        self.assertIn("replication lag", freshness["caveat"])

    def test_primary_is_not_stale(self):
        freshness = normalize.datasource_freshness("primary")
        self.assertFalse(freshness["may_be_stale"])
        self.assertIsNone(freshness["caveat"])

    def test_cache_may_be_expired(self):
        self.assertTrue(normalize.datasource_freshness("cache")["may_be_stale"])

    def test_unknown_role_is_not_assumed_fresh(self):
        freshness = normalize.datasource_freshness(None)
        self.assertIsNone(freshness["may_be_stale"])
        self.assertIn("cannot be assessed", freshness["caveat"])


class TestRollup(unittest.TestCase):
    def test_rollup_over_db_results(self):
        results = [
            normalize.normalize_db_response(db_response(status="completed")),
            normalize.normalize_db_response(db_response(status="denied")),
        ]
        self.assertEqual(normalize.rollup_db_statuses(results), "partial")

    def test_rollup_of_nothing_is_not_started(self):
        self.assertEqual(normalize.rollup_db_statuses([]), "not_started")

    def test_rollup_of_all_success_is_completed(self):
        results = [
            normalize.normalize_db_response(db_response(status="completed")),
            normalize.normalize_db_response(db_response(status="no_rows")),
        ]
        self.assertEqual(normalize.rollup_db_statuses(results), "completed")


class TestSerialisation(unittest.TestCase):
    def test_es_result_is_json_serialisable(self):
        json.dumps(normalize.normalize_es_response(es_response(hits=[hit()], total=1)),
                   ensure_ascii=False)

    def test_db_result_is_json_serialisable(self):
        json.dumps(normalize.normalize_db_response(db_response()), ensure_ascii=False)


if __name__ == "__main__":
    unittest.main()
