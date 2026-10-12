"""
Redaction: strip private credentials, keep the business facts.

The policy is the one set in commit ``89d53a0`` (``SKILL.md:322`` and
``html-report-spec.md:440-460``):

* **Mask** passwords, API keys, tokens, private keys, full card numbers,
  credentials - and request-header authentication such as ``Authorization``.
* **Keep** business keys (``merchant_id``, ``order_id``, ``user_id``, ...) and
  contact details (``email``, ``phone``) in full, because a root-cause report
  that cannot name the merchant or the order is not actionable.

``log-structure-analysis.md:311`` still says business keys should be redacted.
That file predates the policy change and is wrong; ``tests/test_redact.py``
asserts the current policy against the actual example trace, so the stale claim
cannot quietly come back.

This runs **before** data reaches report-data, so nothing downstream has to
remember to escape a credential - and templates never receive one.
"""

from __future__ import annotations

import re
from typing import Any

#: What a masked value becomes.
REDACTED = "***"

#: Keys whose value is a credential no matter what it looks like.
_SENSITIVE_KEY = re.compile(
    r"(password|passwd|pwd|secret|token|api[-_]?key|private[-_]?key|"
    r"credential|authorization|cookie|client[-_]?secret|access[-_]?key)",
    re.IGNORECASE,
)

#: Keys kept verbatim even though they look id-ish. Checked before _SENSITIVE_KEY
#: so that a future rename cannot accidentally start masking business keys.
PRESERVED_KEYS = (
    "id",
    "merchant_id",
    "order_id",
    "user_id",
    "customer_id",
    "campaign_id",
    "task_id",
    "correlation_id",
    "ref_id",
    "trace_id",
    "request_id",
    "email",
    "phone",
    "mobile",
)

#: ``password=hunter2`` / ``token: "abc"`` inside free-form log text.
_INLINE_SECRET = re.compile(
    r"(?i)\b(password|passwd|pwd|secret|token|api[-_]?key|authorization|"
    r"client[-_]?secret|access[-_]?key)"
    r"(\s*[=:]\s*)"
    r"(\"[^\"]*\"|'[^']*'|[^\s,;&\"'}\]]+)"
)

#: Any length >= 1: requiring a minimum length would let a short credential
#: slip past to the inline rule, which stops at the space and would mask only
#: the word "Bearer".
_BEARER = re.compile(r"(?i)\b(Bearer|Basic)\s+[A-Za-z0-9\-._~+/=]{1,}")

#: JSON Web Tokens: three dot-separated base64url segments starting ``eyJ``.
_JWT = re.compile(
    r"\beyJ[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]*"
)

_PEM_BLOCK = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----",
    re.DOTALL,
)

#: US SSN shape. Deliberately narrow - a bare 9-digit number is far more likely
#: to be an id than an SSN.
_SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")

#: 13-19 digits, optionally separated. Confirmed by Luhn below before masking,
#: so ordinary long numbers (timestamps, elapsed times) survive untouched.
_CARD_CANDIDATE = re.compile(r"\b\d(?:[ -]?\d){12,18}\b")


def _luhn_ok(digits: str) -> bool:
    """Luhn checksum - the deterministic filter that keeps false positives out."""
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char)
        if index % 2 == 1:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total % 10 == 0


def _mask_card(match: re.Match) -> str:
    """Mask every digit but the last four, preserving the original layout."""
    raw = match.group(0)
    digits = re.sub(r"\D", "", raw)
    if not _luhn_ok(digits):
        return raw

    keep_from = len(digits) - 4
    seen = 0
    out: list[str] = []
    for char in raw:
        if char.isdigit():
            out.append(char if seen >= keep_from else "*")
            seen += 1
        else:
            out.append(char)
    return "".join(out)


def redact_text(text: str) -> tuple[str, list[dict[str, str]]]:
    """Mask credentials inside free-form text (log messages, stack traces).

    Returns ``(redacted_text, findings)``. Findings name the rule and the
    location but never the secret itself.
    """
    findings: list[dict[str, str]] = []

    # Order matters. The credential-shaped rules run before the generic
    # `key=value` rule: given "Authorization: Bearer TOKEN", the inline rule
    # would consume only "Bearer" (its value group stops at the space) and
    # leave the token itself in the clear.
    if _PEM_BLOCK.search(text):
        findings.append({"rule": "private_key", "detail": "pem private key block"})
        text = _PEM_BLOCK.sub(REDACTED, text)

    if _BEARER.search(text):
        findings.append({"rule": "bearer_token", "detail": "authorization header value"})
        text = _BEARER.sub(REDACTED, text)

    if _JWT.search(text):
        findings.append({"rule": "jwt", "detail": "json web token"})
        text = _JWT.sub(REDACTED, text)

    def _inline(match: re.Match) -> str:
        findings.append({"rule": "inline_secret", "detail": match.group(1).lower()})
        return f"{match.group(1)}{match.group(2)}{REDACTED}"

    text = _INLINE_SECRET.sub(_inline, text)

    if _SSN.search(text):
        findings.append({"rule": "ssn", "detail": "national id shape"})
        text = _SSN.sub(REDACTED, text)

    if _CARD_CANDIDATE.search(text):
        masked = _CARD_CANDIDATE.sub(_mask_card, text)
        if masked != text:
            findings.append({"rule": "card_number", "detail": "kept last four digits"})
            text = masked

    return text, findings


def _is_preserved(key: str) -> bool:
    return key.strip().lower().replace("-", "_") in PRESERVED_KEYS


def _walk(value: Any, path: str, findings: list[dict[str, str]]) -> Any:
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            child_path = f"{path}.{key}" if path else str(key)
            if _is_preserved(str(key)):
                result[key] = _walk(item, child_path, findings)
            elif _SENSITIVE_KEY.search(str(key)):
                if item in (None, "", {}, []):
                    result[key] = item
                    continue
                result[key] = REDACTED
                findings.append({"rule": "sensitive_key", "path": child_path})
            else:
                result[key] = _walk(item, child_path, findings)
        return result

    if isinstance(value, list):
        return [
            _walk(item, f"{path}[{index}]", findings)
            for index, item in enumerate(value)
        ]

    if isinstance(value, str):
        redacted, text_findings = redact_text(value)
        for finding in text_findings:
            findings.append({**finding, "path": path})
        return redacted

    return value


def redact(value: Any) -> tuple[Any, list[dict[str, str]]]:
    """Recursively redact a JSON-like structure.

    Returns ``(redacted_value, findings)``. Safe to apply twice: the masked
    marker matches no rule, so a second pass is a no-op.
    """
    findings: list[dict[str, str]] = []
    return _walk(value, "", findings), findings


def redact_headers(headers: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Redact a header map, masking authentication headers rather than dropping them.

    Keeping the header name preserves the fact that authentication was present -
    evidence a report reader may need - while the credential itself never lands.
    """
    findings: list[dict[str, str]] = []
    result: dict[str, Any] = {}
    for name, value in headers.items():
        if _SENSITIVE_KEY.search(str(name)):
            result[name] = REDACTED if value not in (None, "") else value
            findings.append({"rule": "auth_header", "path": f"headers.{name}"})
        else:
            result[name] = _walk(value, f"headers.{name}", findings)
    return result, findings
