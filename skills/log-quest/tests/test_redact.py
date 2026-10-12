"""Tests for the redaction policy.

The policy under test is the one set in commit 89d53a0: mask credentials, keep
business keys and contact details. ``log-structure-analysis.md:311`` still
claims merchant_id should be redacted; several tests here assert the opposite
so that stale claim cannot quietly return.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from _lib import redact as R

EXAMPLES = Path(__file__).parent.parent / "examples"

#: Luhn-valid test card. The checksum is what separates a card number from any
#: other long digit run, so the tests exercise both sides of it.
VALID_CARD = "4111111111111111"
INVALID_CARD = "4111111111111112"


class TestBusinessKeysAreKept(unittest.TestCase):
    """A root-cause report that cannot name the merchant is not actionable."""

    def test_business_keys_survive(self):
        payload = {
            "merchant_id": "d5673e51-9e7b-4e64-957d-767b67df8db7",
            "order_id": "ORD-123",
            "user_id": "u-9",
            "customer_id": "c-1",
            "campaign_id": "camp-1",
        }
        redacted, findings = R.redact(payload)
        self.assertEqual(redacted, payload)
        self.assertEqual(findings, [])

    def test_contact_details_survive(self):
        payload = {"email": "someone@example.com", "phone": "+1-555-0100"}
        redacted, findings = R.redact(payload)
        self.assertEqual(redacted, payload)
        self.assertEqual(findings, [])

    def test_tracing_identifiers_survive(self):
        payload = {
            "id": "A1258818F02B8859C9E8",
            "correlation_id": "A1258818EADBFBE7C5BC",
            "ref_id": "A1258818EADBFBE7C5BC",
            "request_id": "req-1",
        }
        redacted, _ = R.redact(payload)
        self.assertEqual(redacted, payload)

    def test_evidence_id_shaped_hex_is_not_mistaken_for_a_secret(self):
        """Uppercase hex ids look like nothing else we mask - leave them alone."""
        payload = {"document_id": "A1258818F02B8859C9E8", "sha": "AB12CD34EF56"}
        redacted, findings = R.redact(payload)
        self.assertEqual(redacted, payload)
        self.assertEqual(findings, [])

    def test_preserved_keys_never_also_match_the_sensitive_pattern(self):
        """Guard: a future rename must not start masking a business key."""
        for key in R.PRESERVED_KEYS:
            self.assertIsNone(R._SENSITIVE_KEY.search(key), key)


class TestCredentialsAreMasked(unittest.TestCase):
    def test_sensitive_keys_are_masked(self):
        payload = {
            "password": "hunter2",
            "api_key": "abc123",
            "secret": "shh",
            "access_token": "tok",
            "client_secret": "cs",
        }
        redacted, findings = R.redact(payload)
        for key in payload:
            self.assertEqual(redacted[key], R.REDACTED, key)
        self.assertEqual(len(findings), 5)
        self.assertTrue(all(f["rule"] == "sensitive_key" for f in findings))

    def test_empty_sensitive_values_are_left_alone(self):
        redacted, findings = R.redact({"password": "", "token": None})
        self.assertEqual(redacted, {"password": "", "token": None})
        self.assertEqual(findings, [])

    def test_findings_never_contain_the_secret(self):
        secret = "super-secret-value-should-not-appear"
        _, findings = R.redact({"password": secret, "note": f"password={secret}"})
        blob = json.dumps(findings)
        self.assertNotIn(secret, blob)

    def test_authorization_header_is_masked(self):
        redacted, findings = R.redact({"Authorization": "Bearer abcdefghijklmnop"})
        self.assertEqual(redacted["Authorization"], R.REDACTED)
        self.assertEqual(findings[0]["rule"], "sensitive_key")

    def test_redact_headers_keeps_the_name_masks_the_value(self):
        """Keeping the header name preserves the fact auth was present."""
        redacted, findings = R.redact_headers({
            "Accept": "application/json",
            "Authorization": "Bearer abcdefghijklmnop",
            "Cookie": "session=xyz",
        })
        self.assertEqual(redacted["Accept"], "application/json")
        self.assertEqual(redacted["Authorization"], R.REDACTED)
        self.assertEqual(redacted["Cookie"], R.REDACTED)
        self.assertEqual(len(findings), 2)


class TestTextPatterns(unittest.TestCase):
    def test_inline_assignment(self):
        redacted, findings = R.redact_text("connecting with password=hunter2 now")
        self.assertNotIn("hunter2", redacted)
        self.assertIn("password=", redacted)
        self.assertEqual(findings[0]["rule"], "inline_secret")

    def test_quoted_inline_assignment(self):
        redacted, _ = R.redact_text('token: "abc-123-xyz"')
        self.assertNotIn("abc-123-xyz", redacted)

    def test_bearer_token(self):
        redacted, findings = R.redact_text(
            "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9abcdefgh")
        self.assertNotIn("eyJhbGciOiJIUzI1NiJ9abcdefgh", redacted)
        self.assertIn("bearer_token", [f["rule"] for f in findings])

    def test_short_bearer_token_is_not_leaked(self):
        """Regression: a length floor here let the token survive while the
        inline rule masked only the word "Bearer"."""
        redacted, _ = R.redact_text("Authorization: Bearer abc")
        self.assertNotIn("abc", redacted)
        self.assertEqual(redacted, "Authorization: ***")

    def test_authorization_scheme_never_survives_alone(self):
        for header in ("Authorization: Bearer t0ken",
                       "authorization: Basic dXNlcjpwYXNz",
                       "Authorization: token=short"):
            redacted, _ = R.redact_text(header)
            self.assertNotIn("t0ken", redacted)
            self.assertNotIn("dXNlcjpwYXNz", redacted)
            self.assertNotIn("short", redacted)

    def test_jwt(self):
        token = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dBjftJeZ4CVP"
        redacted, findings = R.redact_text(f"cookie session={token}")
        self.assertNotIn(token, redacted)
        self.assertIn("jwt", [f["rule"] for f in findings])

    def test_pem_private_key_block(self):
        text = ("-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA\n"
                "-----END RSA PRIVATE KEY-----")
        redacted, findings = R.redact_text(text)
        self.assertNotIn("MIIEowIBAAKCAQEA", redacted)
        self.assertIn("private_key", [f["rule"] for f in findings])

    def test_ssn_shape(self):
        redacted, findings = R.redact_text("ssn 123-45-6789 on file")
        self.assertNotIn("123-45-6789", redacted)
        self.assertIn("ssn", [f["rule"] for f in findings])

    def test_luhn_valid_card_keeps_only_the_last_four(self):
        redacted, findings = R.redact_text(f"card {VALID_CARD} charged")
        self.assertNotIn(VALID_CARD, redacted)
        self.assertIn("1111", redacted)
        self.assertIn("card_number", [f["rule"] for f in findings])

    def test_card_with_separators_preserves_layout(self):
        redacted, _ = R.redact_text("card 4111-1111-1111-1111 charged")
        self.assertEqual(redacted, "card ****-****-****-1111 charged")

    def test_number_failing_luhn_is_left_alone(self):
        """The checksum is what keeps ordinary long numbers safe."""
        text = f"reference {INVALID_CARD} unchanged"
        redacted, findings = R.redact_text(text)
        self.assertEqual(redacted, text)
        self.assertEqual(findings, [])

    def test_clean_text_produces_no_findings(self):
        text = "merchant_id=d5673e51-9e7b-4e64-957d-767b67df8db7 status=ERROR"
        redacted, findings = R.redact_text(text)
        self.assertEqual(redacted, text)
        self.assertEqual(findings, [])


class TestNestedStructures(unittest.TestCase):
    def test_nested_dicts_and_lists_are_walked(self):
        payload = {
            "request": {
                "headers": {"Authorization": "Bearer xyzxyzxyzxyz"},
                "body": {"merchant_id": "m-1", "password": "p"},
            },
            "items": [{"token": "t1"}, {"order_id": "o-1"}],
        }
        redacted, findings = R.redact(payload)

        self.assertEqual(redacted["request"]["headers"]["Authorization"], R.REDACTED)
        self.assertEqual(redacted["request"]["body"]["merchant_id"], "m-1")
        self.assertEqual(redacted["request"]["body"]["password"], R.REDACTED)
        self.assertEqual(redacted["items"][0]["token"], R.REDACTED)
        self.assertEqual(redacted["items"][1]["order_id"], "o-1")

    def test_findings_carry_a_path(self):
        _, findings = R.redact({"request": {"headers": {"Authorization": "Bearer x"}}})
        self.assertEqual(findings[0]["path"], "request.headers.Authorization")

    def test_scalars_pass_through(self):
        self.assertEqual(R.redact(42), (42, []))
        self.assertEqual(R.redact(None), (None, []))
        self.assertEqual(R.redact(True), (True, []))


class TestIdempotence(unittest.TestCase):
    def test_redacted_output_is_a_fixed_point(self):
        """The guarantee that matters: re-running cannot corrupt or re-reveal.

        Findings still fire on the second pass - the *key* is sensitive whatever
        its value - so the assertion is about the data, not the report.
        """
        payload = {
            "password": "hunter2",
            "note": "token=abc123",
            "merchant_id": "m-1",
            "card": VALID_CARD,
        }
        once, _ = R.redact(payload)
        twice, second_findings = R.redact(once)

        self.assertEqual(once, twice)
        self.assertNotIn("hunter2", json.dumps(twice))
        self.assertNotIn("abc123", json.dumps(twice))
        self.assertNotIn("hunter2", json.dumps(second_findings))


class TestShippedExample(unittest.TestCase):
    """The real trace, to prove the policy against actual data."""

    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(
            (EXAMPLES / "input-error-log.json").read_text(encoding="utf-8"))

    def test_business_key_in_the_action_log_survives(self):
        redacted, _ = R.redact(self.doc["action_log"])
        self.assertEqual(
            redacted["_source"]["context"]["merchant_id"][0],
            "d5673e51-9e7b-4e64-957d-767b67df8db7",
        )

    def test_trace_content_survives_intact(self):
        """Nothing in a normal trace is a credential, so nothing is masked."""
        content = self.doc["trace_log"]["_source"]["content"]
        redacted, findings = R.redact_text(content)
        self.assertEqual(redacted, content)
        self.assertEqual(findings, [])

    def test_timestamps_and_elapsed_times_are_not_mangled(self):
        content = self.doc["trace_log"]["_source"]["content"]
        redacted, _ = R.redact_text(content)
        self.assertIn("2026-10-09T15:59:59.999999999Z", redacted)
        self.assertIn("elapsed=4309781", redacted)

    def test_error_details_survive(self):
        content = self.doc["trace_log"]["_source"]["content"]
        redacted, _ = R.redact_text(content)
        self.assertIn("Unknown column 'channel' in 'where clause'", redacted)
        self.assertIn("errorCode=1054", redacted)

    def test_full_document_redaction_is_json_serialisable(self):
        redacted, _ = R.redact(self.doc)
        json.dumps(redacted, ensure_ascii=False)


if __name__ == "__main__":
    unittest.main()
