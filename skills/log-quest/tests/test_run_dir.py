"""Tests for run-directory state, the clock and idempotent evidence ids."""

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from _lib import clock, contract, run_dir
from _lib.run_dir import RunDir, RunDirError


class RunDirTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        # Resolve up front: macOS temp dirs live under /var, a symlink to
        # /private/var, and run_dir canonicalises paths on create.
        self.root = Path(self._tmp.name).resolve() / ".logquest"
        self.moment = datetime(2026, 10, 12, 9, 30, tzinfo=timezone.utc)

    def tearDown(self):
        self._tmp.cleanup()


class TestClock(unittest.TestCase):
    def test_iso_z_strips_microseconds(self):
        moment = datetime(2026, 10, 12, 9, 30, 0, 123456, tzinfo=timezone.utc)
        self.assertEqual(clock.iso_z(moment), "2026-10-12T09:30:00Z")

    def test_parse_timestamp_accepts_trailing_z(self):
        parsed = clock.parse_timestamp("2026-10-12T09:30:00Z")
        self.assertEqual(parsed.tzinfo, timezone.utc)
        self.assertEqual(clock.iso_z(parsed), "2026-10-12T09:30:00Z")

    def test_parse_timestamp_treats_naive_input_as_utc(self):
        parsed = clock.parse_timestamp("2026-10-12T09:30:00")
        self.assertEqual(parsed.tzinfo, timezone.utc)

    def test_lq_now_overrides_the_clock(self):
        with mock.patch.dict(os.environ, {clock.NOW_ENV_VAR: "2020-01-02T03:04:05Z"}):
            self.assertEqual(clock.now_iso(), "2020-01-02T03:04:05Z")

    def test_investigation_id_matches_the_contract_pattern(self):
        """Cross-module guard: clock and contract must not drift apart."""
        for ordinal in (1, 42, 999):
            value = clock.format_investigation_id(self_moment(), ordinal)
            self.assertRegex(value, contract.INVESTIGATION_ID_PATTERN)

    def test_investigation_id_rejects_zero_ordinal(self):
        with self.assertRaises(ValueError):
            clock.format_investigation_id(self_moment(), 0)


def self_moment():
    return datetime(2026, 10, 12, 9, 30, tzinfo=timezone.utc)


class TestCreateAndLoad(RunDirTestCase):
    def test_create_lays_out_directories_and_state(self):
        run = RunDir.create(self.root, environment="dev", moment=self.moment)

        self.assertTrue((run.path / "state.json").exists())
        self.assertTrue(run.raw_dir.is_dir())
        self.assertTrue(run.derived_dir.is_dir())
        self.assertEqual(run.state["environment"], "dev")
        self.assertEqual(run.state["created_at"], "2026-10-12T09:30:00Z")
        self.assertEqual(run.state["contract_version"], contract.CONTRACT_VERSION)

    def test_create_writes_the_current_pointer(self):
        run = RunDir.create(self.root, moment=self.moment)
        self.assertEqual(run_dir.read_current(self.root), run.path.name)

    def test_create_allocates_sequential_investigation_ids(self):
        first = RunDir.create(self.root, moment=self.moment)
        second = RunDir.create(self.root, moment=self.moment)
        self.assertEqual(first.investigation_id, "inv-20261012-001")
        self.assertEqual(second.investigation_id, "inv-20261012-002")

    def test_sequence_restarts_on_a_new_day(self):
        RunDir.create(self.root, moment=self.moment)
        next_day = datetime(2026, 10, 13, 0, 5, tzinfo=timezone.utc)
        self.assertEqual(
            RunDir.create(self.root, moment=next_day).investigation_id,
            "inv-20261013-001",
        )

    def test_rejects_a_malformed_investigation_id(self):
        with self.assertRaises(RunDirError) as caught:
            RunDir.create(self.root, investigation_id="INV-2026-10-10-001",
                          moment=self.moment)
        self.assertEqual(caught.exception.code, "INPUT_INVALID")

    def test_refuses_to_clobber_an_existing_run(self):
        RunDir.create(self.root, moment=self.moment)
        with self.assertRaises(RunDirError) as caught:
            RunDir.create(self.root, investigation_id="inv-20261012-001",
                          moment=self.moment)
        self.assertEqual(caught.exception.code, "RUN_EXISTS")

    def test_load_roundtrips_state(self):
        run = RunDir.create(self.root, environment="prod", moment=self.moment)
        run.save()
        reloaded = RunDir.load(run.path)
        self.assertEqual(reloaded.investigation_id, run.investigation_id)
        self.assertEqual(reloaded.state["environment"], "prod")

    def test_load_rejects_a_directory_without_state(self):
        empty = Path(self._tmp.name) / "empty"
        empty.mkdir()
        with self.assertRaises(RunDirError) as caught:
            RunDir.load(empty)
        self.assertEqual(caught.exception.code, "RUN_NOT_FOUND")

    def test_load_reports_corrupt_state_as_schema_invalid(self):
        run = RunDir.create(self.root, moment=self.moment)
        (run.path / "state.json").write_text("{not json", encoding="utf-8")
        with self.assertRaises(RunDirError) as caught:
            RunDir.load(run.path)
        self.assertEqual(caught.exception.code, "SCHEMA_INVALID")


class TestResolveRun(RunDirTestCase):
    def test_resolves_by_pointer(self):
        run = RunDir.create(self.root, moment=self.moment)
        self.assertEqual(run_dir.resolve_run(None, self.root), run.path)

    def test_explicit_path_wins(self):
        run = RunDir.create(self.root, moment=self.moment)
        self.assertEqual(run_dir.resolve_run(str(run.path), None), run.path)

    def test_missing_pointer_is_reported(self):
        with self.assertRaises(RunDirError) as caught:
            run_dir.resolve_run(None, self.root)
        self.assertEqual(caught.exception.code, "RUN_NOT_FOUND")

    def test_pointer_to_a_deleted_run_is_reported(self):
        run = RunDir.create(self.root, moment=self.moment)
        (run.path / "state.json").unlink()
        with self.assertRaises(RunDirError) as caught:
            run_dir.resolve_run(None, self.root)
        self.assertEqual(caught.exception.code, "RUN_NOT_FOUND")

    def test_explicit_path_must_contain_state(self):
        with self.assertRaises(RunDirError) as caught:
            run_dir.resolve_run(str(Path(self._tmp.name) / "nowhere"), None)
        self.assertEqual(caught.exception.code, "RUN_NOT_FOUND")


class TestEvidenceAllocation(RunDirTestCase):
    def setUp(self):
        super().setUp()
        self.run = RunDir.create(self.root, moment=self.moment)

    def test_first_ids_are_one_indexed(self):
        evidence_id, created = self.run.allocate_evidence(
            "log", "action-2026.10.10", "A1258818F02B8859C9E8")
        self.assertEqual(evidence_id, "ev-log-001")
        self.assertTrue(created)

    def test_same_document_yields_the_same_id(self):
        """Idempotency is what keeps report anchors stable across re-runs."""
        first, created_first = self.run.allocate_evidence(
            "log", "action-2026.10.10", "A1")
        second, created_second = self.run.allocate_evidence(
            "log", "action-2026.10.10", "A1")

        self.assertEqual(first, second)
        self.assertTrue(created_first)
        self.assertFalse(created_second)
        self.assertEqual(self.run.evidence_ids(), ["ev-log-001"])

    def test_same_document_in_a_different_source_is_distinct(self):
        first, _ = self.run.allocate_evidence("log", "action-2026.10.10", "A1")
        second, _ = self.run.allocate_evidence("log", "action-2026.10.11", "A1")
        self.assertNotEqual(first, second)

    def test_kinds_have_independent_counters(self):
        log_id, _ = self.run.allocate_evidence("log", "s", "1")
        sql_id, _ = self.run.allocate_evidence("sql", "s", "2")
        trace_id, _ = self.run.allocate_evidence("trace", "s", "3")
        self.assertEqual(log_id, "ev-log-001")
        self.assertEqual(sql_id, "ev-sql-001")
        self.assertEqual(trace_id, "ev-trace-001")

    def test_unknown_kind_is_rejected(self):
        with self.assertRaises(RunDirError) as caught:
            self.run.allocate_evidence("nonsense", "s", "1")
        self.assertEqual(caught.exception.code, "INPUT_INVALID")

    def test_entry_records_provenance(self):
        evidence_id, _ = self.run.allocate_evidence(
            "sql", "mysql-report-db", "Q1",
            status="no_rows", datasource_id="mysql-report-db",
            datasource_role="replica", moment=self.moment)
        entry = self.run.require_evidence(evidence_id)

        self.assertEqual(entry["status"], "no_rows")
        self.assertEqual(entry["datasource_role"], "replica")
        self.assertEqual(entry["queried_at"], "2026-10-12T09:30:00Z")

    def test_query_status_recorded_on_evidence_is_normalisable(self):
        evidence_id, _ = self.run.allocate_evidence("sql", "db", "Q1",
                                                    status="no_rows")
        entry = self.run.require_evidence(evidence_id)
        status, warning = contract.normalize_query_status(entry["status"])
        self.assertEqual(status, "no_rows")
        self.assertIsNone(warning)

    def test_require_evidence_rejects_unknown_ids(self):
        with self.assertRaises(RunDirError) as caught:
            self.run.require_evidence("ev-log-999")
        self.assertEqual(caught.exception.code, "EVIDENCE_NOT_FOUND")


class TestPhases(RunDirTestCase):
    def setUp(self):
        super().setUp()
        self.run = RunDir.create(self.root, moment=self.moment)

    def test_all_phases_start_untouched(self):
        self.assertEqual(len(self.run.phases_not_completed()), len(contract.PHASE_KEYS))

    def test_set_phase_records_status(self):
        self.run.set_phase("A_parse_initial_error", "completed")
        pending = dict(self.run.phases_not_completed())
        self.assertNotIn("A_parse_initial_error", pending)

    def test_skipped_counts_as_settled(self):
        self.run.set_phase("B_correlation_search", "skipped")
        pending = dict(self.run.phases_not_completed())
        self.assertNotIn("B_correlation_search", pending)

    def test_unknown_phase_is_rejected(self):
        with self.assertRaises(RunDirError) as caught:
            self.run.set_phase("Z_nonsense", "completed")
        self.assertEqual(caught.exception.code, "INPUT_INVALID")

    def test_unknown_stage_status_is_rejected(self):
        with self.assertRaises(RunDirError) as caught:
            self.run.set_phase("A_parse_initial_error", "done")
        self.assertEqual(caught.exception.code, "INPUT_INVALID")


class TestArtefacts(RunDirTestCase):
    def setUp(self):
        super().setUp()
        self.run = RunDir.create(self.root, moment=self.moment)

    def test_write_raw_keeps_verbatim_payload(self):
        payload = {"_source": {"content": "raw text"}}
        path = self.run.write_raw("trace-A1.json", payload)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), payload)

    def test_write_raw_accepts_text(self):
        path = self.run.write_raw("response.txt", "plain body")
        self.assertEqual(path.read_text(encoding="utf-8"), "plain body\n")

    def test_derived_roundtrip(self):
        self.run.write_derived("timeline.json", [{"step": 1}])
        self.assertEqual(self.run.read_derived("timeline.json"), [{"step": 1}])

    def test_missing_derived_is_reported(self):
        with self.assertRaises(RunDirError) as caught:
            self.run.read_derived("nope.json")
        self.assertEqual(caught.exception.code, "RUN_NOT_FOUND")

    def test_raw_and_derived_are_separate_directories(self):
        """Untrusted log text must never be mistaken for parsed structure."""
        self.assertNotEqual(self.run.raw_dir, self.run.derived_dir)
        self.assertEqual(self.run.raw_dir.name, "raw")
        self.assertEqual(self.run.derived_dir.name, "derived")


class TestSummary(RunDirTestCase):
    def setUp(self):
        super().setUp()
        self.run = RunDir.create(self.root, environment="dev", moment=self.moment)

    def test_summary_is_compact_by_default(self):
        summary = self.run.summary()
        self.assertNotIn("phase_status", summary)
        self.assertNotIn("phases_pending", summary)
        self.assertEqual(summary["phases_pending_count"], len(contract.PHASE_KEYS))
        self.assertEqual(summary["next_phase"]["phase"], "A_parse_initial_error")

    def test_phase_detail_is_opt_in(self):
        summary = self.run.summary(include_phase_detail=True)
        self.assertEqual(set(summary["phase_status"]), set(contract.PHASE_KEYS))

    def test_summary_counts_only_populated_evidence_kinds(self):
        self.run.allocate_evidence("log", "s", "1")
        by_kind = self.run.summary()["evidence_by_kind"]
        self.assertEqual(by_kind, {"log": 1})

    def test_summary_is_json_serialisable(self):
        json.dumps(self.run.summary(), ensure_ascii=False)


if __name__ == "__main__":
    unittest.main()
