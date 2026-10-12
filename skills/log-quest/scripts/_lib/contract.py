#!/usr/bin/env python3
"""
LogQuest contract - the single source of truth for every status vocabulary,
enum and cross-repo field name the skill depends on.

Why this file exists
--------------------
The skill's prose (``references/*.md``) and the Java query service had drifted
into four different status vocabularies and a dozen contradictory field names.
Scripts cannot be deterministic on top of contradictory specs, so every script
reads its enums from here instead of re-deriving them, and ``--check`` fails
when the JSON schemas in ``templates/`` fall out of sync with this module.

Baseline (decision D1 in docs/contract-freeze.md)
-------------------------------------------------
Server-side statuses are taken from the *running code*, not the design doc::

    log-quest-data-search/backend/log-quest-query-service/src/main/java/
        logquest/query/api/response/QueryResponse.java

The design doc is treated as intent, not truth. The disagreements between the
two are recorded in :data:`KNOWN_DIVERGENCES`, so a server-side fix shows up as
a reviewable diff instead of silently changing the skill's behaviour.

Scope
-----
stdlib only. No network, no credentials, no database drivers - the Java service
owns connection, policy and audit (see contract-freeze.md D4).

Usage::

    python3 contract.py --json     # dump the contract as JSON
    python3 contract.py --check    # verify templates/*.schema.json are in sync
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Iterable, Sequence

CONTRACT_VERSION = "1.0.0"

# This module must work both as an import and as `python3 contract.py`, so it
# resolves its own paths from __file__ instead of a package-relative import.
# scripts/logquest/contract.py -> scripts/logquest -> scripts -> skills/log-quest
_SKILL_DIR = Path(__file__).resolve().parent.parent.parent
TEMPLATES_DIR = _SKILL_DIR / "templates"

# Repo-relative references, kept as strings so this module stays dependency-free.
BASELINE_SERVER = (
    "log-quest-data-search/backend/log-quest-query-service/src/main/java/"
    "logquest/query/api/response/QueryResponse.java"
)
BASELINE_DESIGN = (
    "log-quest-data-search/docs/design/log-quest-query-module-design.html"
)


# ============================================================================
# Query status - one single database query. TRUTH = running server code.
# ============================================================================

QUERY_STATUS = (
    "completed",
    "no_rows",
    "denied",
    "timeout",
    "unavailable",
    "truncated",
    "invalid",
    "failed",
)

#: The query ran and returned a usable answer (possibly an empty one).
#: NOTE: ``no_rows`` means "the query succeeded and matched nothing". It does
#: NOT mean the data is absent - see QUERY_STATUS_DID_NOT_RUN's counterpart in
#: references/evidence-and-confidence.md.
QUERY_STATUS_SUCCEEDED = ("completed", "no_rows", "truncated")

#: The query never produced an answer. Any conclusion resting on one of these
#: is unfounded - this is the set the stage-J review lints against.
QUERY_STATUS_DID_NOT_RUN = ("denied", "timeout", "unavailable", "invalid", "failed")

#: Unknown or missing server statuses degrade to this, never to "completed".
QUERY_STATUS_FALLBACK = "failed"

#: ``no_rows`` is the single most misread status in the whole skill: the docs
#: forbid equating it with "data does not exist" (SKILL.md:43,
#: evidence-and-confidence.md:71-76).
QUERY_STATUS_NEVER_MEANS_ABSENT = "no_rows"


# ============================================================================
# Query shape
# ============================================================================

#: Values the server actually assigns to ``query_type``
#: (MySqlQueryExecutor: "sql"; MongoQueryExecutor: "mongo_aggregate"/"mongo_find").
QUERY_TYPE = ("sql", "mongo_find", "mongo_aggregate")

#: ``DatasourceConfig.role`` is a free-form String server-side; these are the
#: convention values the skill relies on for freshness reasoning.
DATASOURCE_ROLE = ("primary", "replica", "cache")


# ============================================================================
# Error codes
# ============================================================================

#: Codes the server can actually emit today.
OBSERVED_ERROR_CODES = (
    "POLICY_VIOLATION",
    "INVALID_REQUEST",
    "EXECUTION_ERROR",
)

#: Codes the design doc promises but the code does not emit yet. Treating
#: these as reachable would make the skill branch on states that never occur.
DOCUMENTED_ERROR_CODES = (
    "QUERY_SYNTAX_ERROR",
    "AUTH_FAILED",
    "DATASOURCE_NOT_AUTHORIZED",
    "OBJECT_NOT_AUTHORIZED",
    "QUERY_POLICY_VIOLATION",
    "QUERY_COST_EXCEEDED",
    "RATE_LIMITED",
    "QUERY_TIMEOUT",
    "DATASOURCE_UNAVAILABLE",
    "INTERNAL_ERROR",
)


# ============================================================================
# Investigation-level status (skill side, not the server)
# ============================================================================

INVESTIGATION_STATUS = ("completed", "partial", "blocked", "failed")

STAGE_STATUS = (
    "not_started",
    "running",
    "completed",
    "partial",
    "failed",
    "skipped",
    "not_authorized",
)

#: The ten investigation phases, keyed exactly as failure-handling.md:337-347
#: names them. Scripts own this map so stage status is recorded by the verb that
#: did the work, never transcribed by hand from the transcript.
PHASE_KEYS = (
    "A_parse_initial_error",
    "B_correlation_search",
    "C_ref_trace",
    "D_business_key_search",
    "E_trace_detail",
    "F_hypothesis",
    "G_database_verification",
    "H_synthesis",
    "I_report_generation",
    "J_final_review",
)

#: Which verb advances each phase. Used to derive `next` hints from the phases
#: actually pending, rather than dumping a canned workflow script.
PHASE_SUGGESTED_VERB: dict[str, str] = {
    "A_parse_initial_error": "locate",
    "B_correlation_search": "flow",
    "C_ref_trace": "chain",
    "D_business_key_search": "keys",
    "E_trace_detail": "trace",
    "F_hypothesis": "hypothesis",
    "G_database_verification": "db",
    "H_synthesis": "classify",
    "I_report_generation": "render",
    "J_final_review": "review",
}

#: Elasticsearch side. Distinct from QUERY_STATUS on purpose: partial shard
#: failures and query timeouts are ES-specific failure modes.
SEARCH_STATUS = ("not_started", "completed", "partial", "failed", "timeout")

#: Rollup of several queries against one datasource. Derived from QUERY_STATUS
#: by :func:`rollup_query_status`; ``not_started`` and ``partial`` exist only
#: at this level, which is exactly why ``partial`` is NOT a query status.
ROLLUP_STATUS = (
    "not_started",
    "completed",
    "partial",
    "failed",
    "denied",
    "timeout",
    "unavailable",
    "invalid",
)


# ============================================================================
# Domain enums (already consistent across the repo - pinned here for the lints)
# ============================================================================

CONFIDENCE = ("high", "medium", "low", "unknown")

ROOT_CAUSE_CATEGORY = (
    "data_error",
    "logic_error",
    "flow_error",
    "network_error",
    "resource_error",
    "config_permission_error",
    "unknown",
)

HYPOTHESIS_STATUS = ("proposed", "testing", "supported", "rejected", "inconclusive")

EVENT_KIND = ("normal", "warning", "failure", "retry", "recovery", "unknown")

EVIDENCE_TYPE = ("log", "sql", "mongo", "metric", "config")


# ============================================================================
# Identifiers
# ============================================================================

#: Decision D3: the investigation id is written into the server's query_audit
#: table, where ops search by it, so it follows the server ecosystem's format
#: rather than the previous ``INV-2026-10-10-001``.
INVESTIGATION_ID_PATTERN = r"^inv-\d{8}-\d{3}$"
INVESTIGATION_ID_EXAMPLE = "inv-20261012-001"

#: Skill-side evidence ids are stable, human-readable and assigned by
#: run_dir.py - never by the model. Server-side evidence ids are treated as
#: opaque strings and imported verbatim; the two namespaces are deliberately
#: not mapped onto each other (see contract-freeze.md D2).
LOCAL_EVIDENCE_KINDS = ("log", "trace", "sql", "mongo", "config", "metric")


def local_evidence_id(kind: str, ordinal: int) -> str:
    """Build a skill-side evidence id, e.g. ``ev-log-001``.

    Stability matters: the same piece of evidence must yield the same id across
    re-runs, otherwise evidence_index grows without bound and report anchors
    (``href="#ev-log-001"``) break.
    """
    if kind not in LOCAL_EVIDENCE_KINDS:
        raise ValueError(f"unknown evidence kind: {kind!r}")
    if ordinal < 1:
        raise ValueError(f"evidence ordinal must be >= 1, got {ordinal!r}")
    return f"ev-{kind}-{ordinal:03d}"


# ============================================================================
# Normalization - the whole point of the module
# ============================================================================


def _warning(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message}


def normalize_query_status(raw: Any) -> tuple[str, dict[str, str] | None]:
    """Map a raw server status onto the frozen vocabulary.

    Unknown values degrade to :data:`QUERY_STATUS_FALLBACK` with a warning -
    never to a success status. A status we do not recognise tells us nothing
    about the data, so it must be treated as "the query did not answer".

    Returns:
        ``(status, warning_or_None)``
    """
    if raw is None or str(raw).strip() == "":
        return QUERY_STATUS_FALLBACK, _warning(
            "STATUS_MISSING",
            "server response carried no status; treated as failed",
        )

    status = str(raw).strip().lower()
    if status in QUERY_STATUS:
        return status, None

    return QUERY_STATUS_FALLBACK, _warning(
        "STATUS_UNKNOWN",
        f"unrecognised server status {raw!r}; treated as {QUERY_STATUS_FALLBACK}",
    )


def normalize_error_code(raw: Any) -> tuple[str | None, dict[str, str] | None]:
    """Pass an error code through, flagging codes we have never seen emitted.

    Deliberately non-blocking: the server contract is still moving, so an
    unknown code is surfaced as drift rather than a hard failure.
    """
    if raw is None or str(raw).strip() == "":
        return None, None

    code = str(raw).strip()
    if code in OBSERVED_ERROR_CODES:
        return code, None
    if code in DOCUMENTED_ERROR_CODES:
        return code, _warning(
            "CONTRACT_DRIFT",
            f"error code {code!r} is documented but not currently emitted by "
            "the server; verified against the running implementation",
        )
    return code, _warning(
        "ERROR_CODE_UNKNOWN",
        f"error code {code!r} is not in the contract; passed through unchanged",
    )


def query_did_run(status: str) -> bool:
    """True when the query actually produced an answer.

    ``no_rows`` counts as having run. This is the predicate the stage-J lint
    uses to reject conclusions resting on queries that never answered.
    """
    return status in QUERY_STATUS_SUCCEEDED


def rollup_query_status(statuses: Iterable[Any]) -> str:
    """Collapse per-query statuses into one datasource-level status.

    Rules: no queries -> ``not_started``; all answered -> ``completed``; all
    failed -> the single distinct failure status, else ``failed``; a mix ->
    ``partial``. This is why ``partial`` belongs to the rollup and not to
    :data:`QUERY_STATUS`.
    """
    normalized = [normalize_query_status(s)[0] for s in statuses]
    if not normalized:
        return "not_started"

    succeeded = [s for s in normalized if s in QUERY_STATUS_SUCCEEDED]
    failed = {s for s in normalized if s in QUERY_STATUS_DID_NOT_RUN}

    if not failed:
        return "completed"
    if not succeeded:
        return failed.pop() if len(failed) == 1 else "failed"
    return "partial"


# ============================================================================
# Divergence ledger - mirrors docs/contract-freeze.md as executable data
# ============================================================================

KNOWN_DIVERGENCES: tuple[dict[str, str], ...] = (
    {
        "id": "DIV-01",
        "topic": "status vocabulary",
        "design_doc": "§4.5 lists 8 statuses including partial",
        "server_code": "QueryResponse.java:52-60 - 8 statuses, no partial",
        "disposition": "adopt code; partial is a rollup-level status (ROLLUP_STATUS)",
    },
    {
        "id": "DIV-02",
        "topic": "error payload",
        "design_doc": "error = {code, message, retryable, details}",
        "server_code": "QueryError.java - no details field",
        "disposition": "adopt code; do not read .details",
    },
    {
        "id": "DIV-03",
        "topic": "error codes",
        "design_doc": "§4.6 table of 11 codes",
        "server_code": "QueryController.java:38-44, MySqlQueryExecutor.java:60 "
        "- only POLICY_VIOLATION / INVALID_REQUEST / EXECUTION_ERROR",
        "disposition": "pin observed set; documented set recorded as unreachable",
    },
    {
        "id": "DIV-04",
        "topic": "query_summary",
        "design_doc": "§9 Round 3 claims it was added to the response",
        "server_code": "QueryResponse.java - absent",
        "disposition": "skill stores what it sent instead",
    },
    {
        "id": "DIV-05",
        "topic": "freshness_hint",
        "design_doc": "§9 Round 3 claims it was added to the response",
        "server_code": "QueryResponse.java - absent (datasource_role is present)",
        "disposition": "derive freshness from datasource_role == replica",
    },
    {
        "id": "DIV-06",
        "topic": "http status codes",
        "design_doc": "§4.6 maps codes to 400/403/422/429/503/504/500",
        "server_code": "QueryController.java:64-73 - httpStatus argument unused",
        "disposition": "branch on body.status/error.code only, never on HTTP code",
    },
    {
        "id": "DIV-07",
        "topic": "evidence_id",
        "design_doc": "ev-20261012-0001",
        "server_code": "MySqlQueryExecutor.java:54 emits a raw UUID; "
        "EvidenceService.generateEvidenceId() is dead code",
        "disposition": "treat server evidence_id as opaque, never parse it",
    },
    {
        "id": "DIV-08",
        "topic": "principal",
        "design_doc": "Bearer token resolved to a principal",
        "server_code": "QueryController.java:34 reads X-Principal, default anonymous",
        "disposition": "out of skill scope; flagged to the server team",
    },
    {
        "id": "DIV-09",
        "topic": "SQL policy enforcement",
        "design_doc": "§5.1 L1 AST validation + L2 object whitelist",
        "server_code": "SqlAstValidator.java:14-41 does substring checks; the "
        "allowedTables branch body is empty",
        "disposition": "client adds no policy layer; blocked on server fix",
    },
    {
        "id": "DIV-10",
        "topic": "query execution",
        "design_doc": "§7 executes against MySQL/MongoDB",
        "server_code": "MySqlQueryExecutor.java:42 and MongoQueryExecutor.java "
        "(both branches) are placeholders returning no_rows unconditionally",
        "disposition": "stage G cannot return real evidence yet; fixtures only",
    },
    {
        "id": "DIV-11",
        "topic": "investigation_id format",
        "design_doc": "§4.1 example inv-20261012-001",
        "server_code": "validated as non-blank only",
        "disposition": "adopt inv-YYYYMMDD-NNN (D3)",
    },
)


# ============================================================================
# Schema bindings - what --check verifies
# ============================================================================

#: ``(schema file, JSON pointer, contract constant name)``
SCHEMA_ENUM_BINDINGS: tuple[tuple[str, str, str], ...] = (
    # investigation-result.schema.json
    ("investigation-result.schema.json", "/properties/status/enum",
     "INVESTIGATION_STATUS"),
    ("investigation-result.schema.json",
     "/properties/primary_root_cause/properties/category/enum",
     "ROOT_CAUSE_CATEGORY"),
    ("investigation-result.schema.json",
     "/properties/primary_root_cause/properties/confidence/enum",
     "CONFIDENCE"),
    ("investigation-result.schema.json",
     "/properties/timeline/items/properties/event_kind/enum", "EVENT_KIND"),
    ("investigation-result.schema.json",
     "/properties/hypotheses/items/properties/category/enum",
     "ROOT_CAUSE_CATEGORY"),
    ("investigation-result.schema.json",
     "/properties/hypotheses/items/properties/status/enum", "HYPOTHESIS_STATUS"),
    ("investigation-result.schema.json",
     "/properties/hypotheses/items/properties/confidence/enum", "CONFIDENCE"),
    ("investigation-result.schema.json",
     "/properties/database_checks/items/properties/status/enum", "QUERY_STATUS"),
    ("investigation-result.schema.json",
     "/properties/database_checks/items/properties/query_type/enum", "QUERY_TYPE"),
    ("investigation-result.schema.json",
     "/properties/evidence_index/items/properties/type/enum", "EVIDENCE_TYPE"),
    ("investigation-result.schema.json",
     "/properties/coverage_and_limitations/properties/log_search_status/enum",
     "SEARCH_STATUS"),
    ("investigation-result.schema.json",
     "/properties/coverage_and_limitations/properties/database_query_status/enum",
     "ROLLUP_STATUS"),
    # report-data.schema.json
    ("report-data.schema.json", "/properties/root_cause/properties/category/enum",
     "ROOT_CAUSE_CATEGORY"),
    ("report-data.schema.json", "/properties/root_cause/properties/confidence/enum",
     "CONFIDENCE"),
    ("report-data.schema.json", "/properties/timeline/items/properties/event_kind/enum",
     "EVENT_KIND"),
    ("report-data.schema.json", "/properties/database_checks/items/properties/status/enum",
     "QUERY_STATUS"),
    ("report-data.schema.json",
     "/properties/database_checks/items/properties/datasource_role/enum",
     "DATASOURCE_ROLE"),
    ("report-data.schema.json", "/properties/evidence_index/items/properties/type/enum",
     "EVIDENCE_TYPE"),
    ("report-data.schema.json",
     "/properties/limitations/properties/log_search_status/enum", "SEARCH_STATUS"),
    ("report-data.schema.json",
     "/properties/limitations/properties/database_query_status/enum", "ROLLUP_STATUS"),
    # hypothesis.schema.json
    ("hypothesis.schema.json", "/properties/category/enum", "ROOT_CAUSE_CATEGORY"),
    ("hypothesis.schema.json", "/properties/status/enum", "HYPOTHESIS_STATUS"),
    ("hypothesis.schema.json", "/properties/confidence/enum", "CONFIDENCE"),
)

#: JSON-schema keywords whose value must equal a contract scalar.
SCHEMA_SCALAR_BINDINGS: tuple[tuple[str, str, str], ...] = (
    ("investigation-result.schema.json", "/properties/investigation_id/pattern",
     "INVESTIGATION_ID_PATTERN"),
)


def _resolve_pointer(document: Any, pointer: str) -> Any:
    """Resolve an RFC 6901 JSON pointer. Raises KeyError when absent."""
    node = document
    for token in pointer.split("/")[1:]:
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(node, list):
            node = node[int(token)]
        else:
            node = node[token]
    return node


def contract_enums() -> dict[str, Sequence[str]]:
    """All enum tuples defined by this module, keyed by constant name."""
    return {
        name: value
        for name, value in sorted(globals().items())
        if isinstance(value, tuple)
        and value
        and all(isinstance(item, str) for item in value)
        and name.isupper()
        and name not in {"BASELINE_SERVER", "BASELINE_DESIGN"}
    }


def check_schemas(templates_dir: Path | None = None) -> list[dict[str, str]]:
    """Verify the JSON schemas carry exactly the contract's enums.

    Returns a list of problem dicts; empty means in sync.
    """
    if templates_dir is None:
        templates_dir = TEMPLATES_DIR

    problems: list[dict[str, str]] = []

    for filename, pointer, constant in SCHEMA_ENUM_BINDINGS + SCHEMA_SCALAR_BINDINGS:
        path = templates_dir / filename
        if not path.exists():
            problems.append({"file": filename, "pointer": pointer,
                             "problem": "schema file missing"})
            continue

        document = json.loads(path.read_text(encoding="utf-8"))
        expected = globals().get(constant)
        if expected is None:
            problems.append({"file": filename, "pointer": pointer,
                             "problem": f"unknown contract constant {constant!r}"})
            continue

        try:
            actual = _resolve_pointer(document, pointer)
        except (KeyError, IndexError, ValueError):
            problems.append({"file": filename, "pointer": pointer,
                             "problem": f"pointer not found in schema; expected {constant}"})
            continue

        if isinstance(expected, str):
            if actual != expected:
                problems.append({"file": filename, "pointer": pointer,
                                 "problem": f"expected {expected!r}, found {actual!r}"})
        elif list(actual) != list(expected):
            problems.append({
                "file": filename,
                "pointer": pointer,
                "problem": (f"{constant} drift: missing "
                            f"{sorted(set(expected) - set(actual))}, "
                            f"unexpected {sorted(set(actual) - set(expected))}"),
            })

    return problems


def as_dict() -> dict[str, Any]:
    """Serialisable snapshot of the contract, for `--json` and for tests."""
    return {
        "contract_version": CONTRACT_VERSION,
        "baseline_server": BASELINE_SERVER,
        "baseline_design": BASELINE_DESIGN,
        "enums": {name: list(value) for name, value in contract_enums().items()},
        "query_status_succeeded": list(QUERY_STATUS_SUCCEEDED),
        "query_status_did_not_run": list(QUERY_STATUS_DID_NOT_RUN),
        "query_status_fallback": QUERY_STATUS_FALLBACK,
        "investigation_id_pattern": INVESTIGATION_ID_PATTERN,
        "observed_error_codes": list(OBSERVED_ERROR_CODES),
        "documented_error_codes": list(DOCUMENTED_ERROR_CODES),
        "local_evidence_kinds": list(LOCAL_EVIDENCE_KINDS),
        "known_divergences": [dict(item) for item in KNOWN_DIVERGENCES],
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="contract.py",
        description="LogQuest contract - single source of truth (read-only).",
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--json", action="store_true",
                       help="print the contract as JSON")
    group.add_argument("--check", action="store_true",
                       help="verify templates/*.schema.json match the contract")
    parser.add_argument("--templates-dir", type=str, default=None,
                        help="override the templates directory (for tests)")
    args = parser.parse_args()

    if args.json:
        print(json.dumps(as_dict(), indent=2, ensure_ascii=False))
        return 0

    problems = check_schemas(
        Path(args.templates_dir) if args.templates_dir else None
    )
    if not problems:
        print(f"contract {CONTRACT_VERSION}: schemas in sync "
              f"({len(SCHEMA_ENUM_BINDINGS) + len(SCHEMA_SCALAR_BINDINGS)} bindings)")
        return 0

    print(f"contract {CONTRACT_VERSION}: {len(problems)} schema drift problem(s)",
          file=sys.stderr)
    for problem in problems:
        print(f"  {problem['file']}{problem['pointer']}: {problem['problem']}",
              file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
