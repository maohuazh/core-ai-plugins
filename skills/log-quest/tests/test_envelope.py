"""Tests for the output envelope and its exit-code contract."""

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from _lib import envelope


def emit_capture(envelope_dict):
    """Run emit() and return (exit_code, parsed_stdout)."""
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = envelope.emit(envelope_dict)
    return code, json.loads(buffer.getvalue())


class TestExitCodes(unittest.TestCase):
    def test_clean_success_is_zero(self):
        self.assertEqual(envelope.exit_code_for(None, []), envelope.EXIT_OK)

    def test_warnings_only_is_one(self):
        self.assertEqual(
            envelope.exit_code_for(None, [envelope.warning("W", "m")]),
            envelope.EXIT_WARNINGS,
        )

    def test_error_codes_map_to_distinct_categories(self):
        self.assertEqual(
            envelope.exit_code_for("ES_UNAVAILABLE"), envelope.EXIT_PRECONDITION)
        self.assertEqual(envelope.exit_code_for("DB_DENIED"), envelope.EXIT_DENIED)
        self.assertEqual(
            envelope.exit_code_for("INPUT_INVALID"), envelope.EXIT_INVALID)
        self.assertEqual(envelope.exit_code_for("INTERNAL"), envelope.EXIT_INTERNAL)

    def test_shard_failure_is_a_warning_not_a_hard_failure(self):
        """Partial shards still yield evidence - that is a degraded success."""
        self.assertEqual(
            envelope.exit_code_for("ES_SHARD_FAILURE"), envelope.EXIT_WARNINGS)

    def test_every_error_code_has_an_exit_code(self):
        for code in envelope.ERROR_CODES:
            self.assertIn(code, envelope.EXIT_CODE_BY_ERROR, code)

    def test_unknown_error_code_falls_back_to_internal(self):
        self.assertEqual(
            envelope.exit_code_for("NO_SUCH_CODE"), envelope.EXIT_INTERNAL)

    def test_exit_codes_are_unique(self):
        codes = [
            envelope.EXIT_OK, envelope.EXIT_WARNINGS, envelope.EXIT_PRECONDITION,
            envelope.EXIT_DENIED, envelope.EXIT_INVALID, envelope.EXIT_INTERNAL,
        ]
        self.assertEqual(len(codes), len(set(codes)))


class TestEnvelopeShape(unittest.TestCase):
    def test_ok_envelope_shape(self):
        built = envelope.make_ok(
            "status", run="/tmp/run",
            data={"a": 1},
            warnings=[envelope.warning("W", "m")],
            evidence=["ev-log-001"],
            next_steps=[envelope.next_step("trace", ["--ids", "x"], "why", True)],
        )
        self.assertTrue(built["ok"])
        self.assertIsNone(built["error"])
        self.assertEqual(built["verb"], "status")
        self.assertEqual(built["evidence"], ["ev-log-001"])
        self.assertEqual(built["next"][0]["required"], True)

    def test_error_envelope_shape(self):
        built = envelope.make_error("status", "RUN_NOT_FOUND", "gone")
        self.assertFalse(built["ok"])
        self.assertEqual(built["error"]["code"], "RUN_NOT_FOUND")
        self.assertEqual(built["data"], None)

    def test_unknown_error_code_is_coerced_not_leaked(self):
        built = envelope.make_error("status", "MADE_UP", "boom")
        self.assertEqual(built["error"]["code"], "INTERNAL")
        self.assertIn("MADE_UP", built["error"]["message"])

    def test_envelopes_are_json_serialisable(self):
        json.dumps(envelope.make_ok("status"), ensure_ascii=False)
        json.dumps(envelope.make_error("status", "INTERNAL", "x"), ensure_ascii=False)


class TestEmission(unittest.TestCase):
    def test_emit_success_returns_zero(self):
        code, payload = emit_capture(envelope.make_ok("status", data={}))
        self.assertEqual(code, envelope.EXIT_OK)
        self.assertTrue(payload["ok"])

    def test_emit_warning_returns_one(self):
        code, _ = emit_capture(
            envelope.make_ok("status", warnings=[envelope.warning("W", "m")]))
        self.assertEqual(code, envelope.EXIT_WARNINGS)

    def test_emit_error_returns_mapped_code(self):
        code, payload = emit_capture(
            envelope.make_error("db", "DB_DENIED", "not allowed"))
        self.assertEqual(code, envelope.EXIT_DENIED)
        self.assertFalse(payload["ok"])


class TestRunGuarded(unittest.TestCase):
    def test_verb_error_becomes_structured_envelope(self):
        def handler():
            raise envelope.VerbError("EVIDENCE_NOT_FOUND", "ev-log-009 is unknown")

        code, payload = emit_capture_guarded("render", handler)
        self.assertEqual(code, envelope.EXIT_INVALID)
        self.assertEqual(payload["error"]["code"], "EVIDENCE_NOT_FOUND")
        self.assertEqual(payload["verb"], "render")

    def test_unexpected_exception_still_yields_json_on_stdout(self):
        """Rule 1: stdout is always parseable, even when the script is buggy."""

        def handler():
            raise ZeroDivisionError("division by zero")

        code, payload = emit_capture_guarded("status", handler)
        self.assertEqual(code, envelope.EXIT_INTERNAL)
        self.assertEqual(payload["error"]["code"], "INTERNAL")
        self.assertIn("ZeroDivisionError", payload["error"]["message"])

    def test_verb_error_details_and_retryable_survive(self):
        def handler():
            raise envelope.VerbError("ES_TIMEOUT", "timed out",
                                     details={"timeout_s": 30}, retryable=True)

        _, payload = emit_capture_guarded("flow", handler)
        self.assertTrue(payload["error"]["retryable"])
        self.assertEqual(payload["error"]["details"], {"timeout_s": 30})


def emit_capture_guarded(verb, handler):
    """Run run_guarded, silencing the stderr traceback it may print."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = envelope.run_guarded(verb, handler)
    return code, json.loads(out.getvalue())


if __name__ == "__main__":
    unittest.main()
