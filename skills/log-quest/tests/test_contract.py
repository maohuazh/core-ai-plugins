"""Tests for the LogQuest contract module.

The last test in this file is the drift guard: it fails whenever
``templates/*.schema.json`` disagrees with ``scripts/logquest/contract.py``.
That is what keeps the contract a single source of truth instead of a fifth
competing spec.
"""

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from logquest import contract


class TestNormalizeQueryStatus(unittest.TestCase):
    def test_known_statuses_pass_through(self):
        for status in contract.QUERY_STATUS:
            normalized, warning = contract.normalize_query_status(status)
            self.assertEqual(normalized, status)
            self.assertIsNone(warning)

    def test_status_is_case_and_whitespace_insensitive(self):
        normalized, warning = contract.normalize_query_status("  NO_ROWS ")
        self.assertEqual(normalized, "no_rows")
        self.assertIsNone(warning)

    def test_unknown_status_degrades_to_failed_with_warning(self):
        normalized, warning = contract.normalize_query_status("partial")
        self.assertEqual(normalized, contract.QUERY_STATUS_FALLBACK)
        self.assertIsNotNone(warning)
        self.assertEqual(warning["code"], "STATUS_UNKNOWN")

    def test_missing_status_is_not_treated_as_success(self):
        for raw in (None, "", "   "):
            normalized, warning = contract.normalize_query_status(raw)
            self.assertEqual(normalized, contract.QUERY_STATUS_FALLBACK)
            self.assertEqual(warning["code"], "STATUS_MISSING")

    def test_unknown_status_never_becomes_completed(self):
        """The whole point: an unrecognised status must not read as success."""
        for raw in ("PARTIAL", "ok", "SUCCESS", "0", "null"):
            normalized, _ = contract.normalize_query_status(raw)
            self.assertNotIn(normalized, contract.QUERY_STATUS_SUCCEEDED)


class TestNormalizeErrorCode(unittest.TestCase):
    def test_observed_code_passes_through_silently(self):
        code, warning = contract.normalize_error_code("POLICY_VIOLATION")
        self.assertEqual(code, "POLICY_VIOLATION")
        self.assertIsNone(warning)

    def test_documented_but_unemitted_code_is_flagged_as_drift(self):
        code, warning = contract.normalize_error_code("QUERY_TIMEOUT")
        self.assertEqual(code, "QUERY_TIMEOUT")
        self.assertEqual(warning["code"], "CONTRACT_DRIFT")

    def test_unknown_code_passes_through_with_warning(self):
        code, warning = contract.normalize_error_code("SOMETHING_NEW")
        self.assertEqual(code, "SOMETHING_NEW")
        self.assertEqual(warning["code"], "ERROR_CODE_UNKNOWN")

    def test_absent_code_yields_nothing(self):
        self.assertEqual(contract.normalize_error_code(None), (None, None))
        self.assertEqual(contract.normalize_error_code(""), (None, None))

    def test_observed_and_documented_sets_do_not_overlap(self):
        overlap = set(contract.OBSERVED_ERROR_CODES) & set(
            contract.DOCUMENTED_ERROR_CODES
        )
        self.assertEqual(overlap, set())


class TestQueryDidRun(unittest.TestCase):
    def test_succeeded_statuses_did_run(self):
        for status in contract.QUERY_STATUS_SUCCEEDED:
            self.assertTrue(contract.query_did_run(status), status)

    def test_failure_statuses_did_not_run(self):
        for status in contract.QUERY_STATUS_DID_NOT_RUN:
            self.assertFalse(contract.query_did_run(status), status)

    def test_no_rows_counts_as_having_run(self):
        """no_rows is a real answer - it just is not evidence of absence."""
        self.assertTrue(contract.query_did_run("no_rows"))


class TestRollupQueryStatus(unittest.TestCase):
    def test_no_queries_is_not_started(self):
        self.assertEqual(contract.rollup_query_status([]), "not_started")

    def test_all_succeeded_is_completed(self):
        self.assertEqual(
            contract.rollup_query_status(["completed", "no_rows"]), "completed"
        )

    def test_all_failed_returns_the_single_failure_mode(self):
        self.assertEqual(
            contract.rollup_query_status(["denied", "denied"]), "denied"
        )

    def test_all_failed_with_mixed_modes_is_failed(self):
        self.assertEqual(
            contract.rollup_query_status(["denied", "timeout"]), "failed"
        )

    def test_mixed_outcomes_is_partial(self):
        self.assertEqual(
            contract.rollup_query_status(["completed", "denied"]), "partial"
        )

    def test_rollup_output_is_always_in_rollup_status(self):
        samples = [
            [], ["completed"], ["denied"], ["denied", "timeout"],
            ["completed", "timeout"], ["garbage"], ["NO_ROWS", "denied"],
        ]
        for statuses in samples:
            self.assertIn(contract.rollup_query_status(statuses),
                          contract.ROLLUP_STATUS, statuses)

    def test_partial_is_not_a_query_status(self):
        """partial belongs to the rollup; the server never emits it per query."""
        self.assertNotIn("partial", contract.QUERY_STATUS)


class TestLocalEvidenceId(unittest.TestCase):
    def test_format(self):
        self.assertEqual(contract.local_evidence_id("log", 1), "ev-log-001")
        self.assertEqual(contract.local_evidence_id("trace", 42), "ev-trace-042")
        self.assertEqual(contract.local_evidence_id("sql", 1000), "ev-sql-1000")

    def test_unknown_kind_rejected(self):
        with self.assertRaises(ValueError):
            contract.local_evidence_id("nonsense", 1)

    def test_ordinal_must_be_positive(self):
        with self.assertRaises(ValueError):
            contract.local_evidence_id("log", 0)


class TestEnums(unittest.TestCase):
    def test_no_duplicates(self):
        for name, values in contract.contract_enums().items():
            self.assertEqual(len(values), len(set(values)), f"{name} has duplicates")

    def test_query_status_and_failure_partition_agree(self):
        self.assertEqual(
            set(contract.QUERY_STATUS_SUCCEEDED) | set(contract.QUERY_STATUS_DID_NOT_RUN),
            set(contract.QUERY_STATUS),
        )
        self.assertEqual(
            set(contract.QUERY_STATUS_SUCCEEDED) & set(contract.QUERY_STATUS_DID_NOT_RUN),
            set(),
        )

    def test_query_status_fallback_is_a_real_status(self):
        self.assertIn(contract.QUERY_STATUS_FALLBACK, contract.QUERY_STATUS)

    def test_investigation_id_pattern_matches_its_example(self):
        self.assertRegex(contract.INVESTIGATION_ID_EXAMPLE,
                         contract.INVESTIGATION_ID_PATTERN)
        # The old INV-* shape is deliberately no longer accepted.
        self.assertIsNone(
            re.match(contract.INVESTIGATION_ID_PATTERN, "INV-2026-10-10-001")
        )

    def test_rollup_status_covers_every_failure_mode(self):
        for status in contract.QUERY_STATUS_DID_NOT_RUN:
            self.assertIn(status, contract.ROLLUP_STATUS)


class TestDivergenceLedger(unittest.TestCase):
    def test_every_divergence_is_fully_described(self):
        for item in contract.KNOWN_DIVERGENCES:
            for field in ("id", "topic", "design_doc", "server_code", "disposition"):
                self.assertIn(field, item, item.get("id"))
                self.assertTrue(item[field].strip(), item.get("id"))

    def test_divergence_ids_are_unique(self):
        ids = [item["id"] for item in contract.KNOWN_DIVERGENCES]
        self.assertEqual(len(ids), len(set(ids)))


class TestContractSerialisation(unittest.TestCase):
    def test_as_dict_is_json_serialisable(self):
        payload = json.dumps(contract.as_dict(), ensure_ascii=False)
        self.assertIn(contract.CONTRACT_VERSION, payload)

    def test_as_dict_exposes_known_divergences(self):
        payload = contract.as_dict()
        self.assertEqual(len(payload["known_divergences"]),
                         len(contract.KNOWN_DIVERGENCES))


class TestSchemaDriftGuard(unittest.TestCase):
    """The contract is only a source of truth if drift fails loudly."""

    def test_templates_match_contract(self):
        problems = contract.check_schemas()
        self.assertEqual(
            problems, [],
            "templates/*.schema.json drifted from contract.py:\n" + "\n".join(
                f"  {p['file']}{p['pointer']}: {p['problem']}" for p in problems
            ),
        )

    def test_guard_actually_detects_drift(self):
        """A guard that cannot fail is not a guard."""
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            broken = Path(tmp) / "hypothesis.schema.json"
            broken.write_text(
                json.dumps({
                    "properties": {
                        "category": {"enum": ["made_up_category"]},
                        "status": {"enum": list(contract.HYPOTHESIS_STATUS)},
                        "confidence": {"enum": list(contract.CONFIDENCE)},
                    }
                }),
                encoding="utf-8",
            )
            problems = contract.check_schemas(Path(tmp))
            self.assertTrue(problems)
            self.assertTrue(any("ROOT_CAUSE_CATEGORY" in p["problem"]
                                for p in problems))

    def test_missing_schema_file_is_reported_not_crashed(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            problems = contract.check_schemas(Path(tmp))
            self.assertTrue(problems)
            self.assertTrue(all(p["problem"] == "schema file missing"
                                for p in problems))


class TestGoldenExampleConformsToContract(unittest.TestCase):
    """examples/ is a fixture, not prose - it must obey the same contract.

    The example previously drifted unnoticed (it carried ``INV-2026-10-10-001``
    and ``query_intent`` after both were renamed). This keeps that from
    recurring until step 3 replaces it with a generated golden file.
    """

    @classmethod
    def setUpClass(cls):
        path = Path(__file__).parent.parent / "examples" / "expected-investigation-result.json"
        cls.example = json.loads(path.read_text(encoding="utf-8"))

    def test_investigation_id_matches_pattern(self):
        self.assertRegex(self.example["investigation_id"],
                         contract.INVESTIGATION_ID_PATTERN)

    def test_investigation_status_is_valid(self):
        self.assertIn(self.example["status"], contract.INVESTIGATION_STATUS)

    def test_root_cause_enums_are_valid(self):
        root_cause = self.example["primary_root_cause"]
        self.assertIn(root_cause["category"], contract.ROOT_CAUSE_CATEGORY)
        self.assertIn(root_cause["confidence"], contract.CONFIDENCE)

    def test_timeline_event_kinds_are_valid(self):
        for entry in self.example["timeline"]:
            self.assertIn(entry["event_kind"], contract.EVENT_KIND, entry)

    def test_hypothesis_enums_are_valid(self):
        for hypothesis in self.example["hypotheses"]:
            self.assertIn(hypothesis["category"], contract.ROOT_CAUSE_CATEGORY,
                          hypothesis["hypothesis_id"])
            self.assertIn(hypothesis["status"], contract.HYPOTHESIS_STATUS,
                          hypothesis["hypothesis_id"])
            self.assertIn(hypothesis["confidence"], contract.CONFIDENCE,
                          hypothesis["hypothesis_id"])

    def test_database_check_enums_are_valid(self):
        for check in self.example["database_checks"]:
            self.assertIn(check["status"], contract.QUERY_STATUS, check["query_id"])
            self.assertIn(check["query_type"], contract.QUERY_TYPE, check["query_id"])

    def test_database_query_status_rollup_is_valid(self):
        coverage = self.example["coverage_and_limitations"]
        self.assertIn(coverage["database_query_status"], contract.ROLLUP_STATUS)
        self.assertIn(coverage["log_search_status"], contract.SEARCH_STATUS)

    def test_evidence_index_types_are_valid(self):
        for evidence in self.example["evidence_index"]:
            self.assertIn(evidence["type"], contract.EVIDENCE_TYPE, evidence)

    def test_rollup_agrees_with_individual_query_statuses(self):
        """The example's rollup must be what our rule would compute."""
        statuses = [c["status"] for c in self.example["database_checks"]]
        self.assertEqual(
            self.example["coverage_and_limitations"]["database_query_status"],
            contract.rollup_query_status(statuses),
        )


if __name__ == "__main__":
    unittest.main()
