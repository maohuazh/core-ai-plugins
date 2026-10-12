"""
The output contract every verb speaks: one JSON envelope, one exit code.

Two rules make the difference between a script an agent can branch on and a
script it has to *interpret*:

1. **stdout always carries a single JSON object.** Never a traceback, never a
   progress line, never a partial write. If a verb blows up, the failure is
   reported as a structured ``error.code`` drawn from a closed set - because a
   stack trace invites the model to improvise an explanation, which is exactly
   the nondeterminism these scripts exist to remove.
2. **The exit code alone is enough to branch on.** It maps onto the same
   categories the evidence model already uses, so callers never parse prose.

Deliberately absent: a verb-level ``status`` vocabulary. Domain statuses live in
``data`` (query statuses, investigation status, rollup statuses); inventing one
more vocabulary here would just be a fifth thing to keep in sync.
"""

from __future__ import annotations

import json
import sys
import traceback
from typing import Any, Callable, Iterable, Sequence

from . import contract

# ============================================================================
# Exit codes
# ============================================================================

EXIT_OK = 0            # completed
EXIT_WARNINGS = 1      # completed, but partial / truncated / degraded
EXIT_PRECONDITION = 2  # a prerequisite is missing: unavailable / skipped
EXIT_DENIED = 3        # policy refusal: read-only violation, field not allowed
EXIT_INVALID = 4       # the request or its payload failed validation
EXIT_INTERNAL = 5      # a bug in the script itself

#: Closed set of failure codes. A new failure mode means a new entry here, not
#: a free-form string at the call site.
ERROR_CODES = (
    "INPUT_INVALID",
    "SCHEMA_INVALID",
    "SCHEMA_MISMATCH",
    "EVIDENCE_NOT_FOUND",
    "RUN_NOT_FOUND",
    "RUN_EXISTS",
    "CONTRACT_DRIFT",
    "ES_UNAVAILABLE",
    "ES_TIMEOUT",
    "ES_SHARD_FAILURE",
    "DB_DENIED",
    "DB_TIMEOUT",
    "DB_UNAVAILABLE",
    "WRITE_STATEMENT",
    "FIELD_NOT_WHITELISTED",
    "INTERNAL",
)

EXIT_CODE_BY_ERROR: dict[str, int] = {
    # Prerequisites simply are not there - the caller may retry later.
    "ES_UNAVAILABLE": EXIT_PRECONDITION,
    "ES_TIMEOUT": EXIT_PRECONDITION,
    "DB_UNAVAILABLE": EXIT_PRECONDITION,
    "DB_TIMEOUT": EXIT_PRECONDITION,
    "RUN_NOT_FOUND": EXIT_PRECONDITION,
    # A degraded but usable answer: partial shards still yield evidence.
    "ES_SHARD_FAILURE": EXIT_WARNINGS,
    "CONTRACT_DRIFT": EXIT_WARNINGS,
    # Policy said no. Distinct from "invalid" - the request was well-formed.
    "DB_DENIED": EXIT_DENIED,
    "WRITE_STATEMENT": EXIT_DENIED,
    "FIELD_NOT_WHITELISTED": EXIT_DENIED,
    # The request or its payload is wrong.
    "INPUT_INVALID": EXIT_INVALID,
    "SCHEMA_INVALID": EXIT_INVALID,
    "SCHEMA_MISMATCH": EXIT_INVALID,
    "EVIDENCE_NOT_FOUND": EXIT_INVALID,
    "RUN_EXISTS": EXIT_INVALID,
    "INTERNAL": EXIT_INTERNAL,
}


def exit_code_for(error_code: str | None, warnings: Sequence[dict] = ()) -> int:
    """Map an envelope's content onto a process exit code."""
    if error_code:
        return EXIT_CODE_BY_ERROR.get(error_code, EXIT_INTERNAL)
    return EXIT_WARNINGS if warnings else EXIT_OK


# ============================================================================
# Envelope construction
# ============================================================================


class VerbError(Exception):
    """An expected failure a verb reports as a structured envelope.

    Verb code raises this for conditions the caller can act on (missing run,
    denied query, invalid input). Anything else that escapes a handler is a
    bug and becomes ``INTERNAL``.
    """

    def __init__(self, code: str, message: str, *, details: Any = None,
                 retryable: bool = False, warnings: Iterable[dict] = ()):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details
        self.retryable = retryable
        self.warnings = list(warnings)


def warning(code: str, message: str) -> dict[str, str]:
    """Build a warning entry. ``code`` is free-form by design: warnings are
    informational and must never block; only errors are a closed set."""
    return {"code": code, "message": message}


def next_step(verb: str, argv: Sequence[str], why: str,
              required: bool = False) -> dict[str, Any]:
    """Build a suggested follow-up call.

    ``next`` is derived from what the verb actually returned - never a generic
    script of the whole workflow. Consumers must treat it as a hint, not an
    instruction (see SKILL.md).
    """
    return {"verb": verb, "argv": list(argv), "why": why, "required": required}


def make_ok(verb: str, *, run: str | None = None, data: Any = None,
            warnings: Iterable[dict] = (), evidence: Iterable[str] = (),
            next_steps: Iterable[dict] = ()) -> dict[str, Any]:
    """Build a successful envelope."""
    return {
        "ok": True,
        "verb": verb,
        "contract_version": contract.CONTRACT_VERSION,
        "run": run,
        "data": data,
        "warnings": list(warnings),
        "evidence": list(evidence),
        "next": list(next_steps),
        "error": None,
    }


def make_error(verb: str, code: str, message: str, *,
               run: str | None = None, details: Any = None,
               retryable: bool = False,
               warnings: Iterable[dict] = ()) -> dict[str, Any]:
    """Build a failure envelope.

    An unrecognised ``code`` degrades to ``INTERNAL`` rather than escaping into
    the output: the set of failure codes is part of the interface.
    """
    if code not in ERROR_CODES:
        message = f"{message} (unknown error code {code!r} coerced to INTERNAL)"
        code = "INTERNAL"
    return {
        "ok": False,
        "verb": verb,
        "contract_version": contract.CONTRACT_VERSION,
        "run": run,
        "data": None,
        "warnings": list(warnings),
        "evidence": [],
        "next": [],
        "error": {
            "code": code,
            "message": message,
            "retryable": retryable,
            "details": details,
        },
    }


# ============================================================================
# Emission
# ============================================================================


def emit(envelope: dict[str, Any]) -> int:
    """Print the envelope as JSON and return the matching exit code."""
    print(json.dumps(envelope, indent=2, ensure_ascii=False))
    error_code = (envelope.get("error") or {}).get("code")
    return exit_code_for(error_code, envelope.get("warnings") or ())


def run_guarded(verb: str, handler: Callable[[], dict[str, Any]],
                debug: bool = False) -> int:
    """Run a verb handler, guaranteeing a JSON envelope on stdout.

    Any exception becomes an ``INTERNAL`` envelope. The traceback goes to
    stderr only, so stdout stays machine-readable while the detail is still
    recoverable when a human is debugging.
    """
    try:
        return emit(handler())
    except SystemExit:
        raise
    except VerbError as exc:
        return emit(make_error(
            verb, exc.code, exc.message,
            details=exc.details, retryable=exc.retryable, warnings=exc.warnings,
        ))
    except Exception as exc:  # noqa: BLE001 - the whole point is to catch everything
        traceback.print_exc(file=sys.stderr)
        envelope = make_error(
            verb, "INTERNAL",
            f"{type(exc).__name__}: {exc}",
            details={"traceback_on_stderr": True} if not debug else None,
        )
        return emit(envelope)
