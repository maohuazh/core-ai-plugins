"""
Normalize upstream responses into contract statuses plus honest warnings.

Two sources are handled:

* **Elasticsearch** search responses (phases A-E) - status comes from
  ``timed_out``, ``_shards.failed``, ``hits.total.relation`` and the hit count.
* **The Java query service** responses (phase G) - status comes from the
  response body, never from the HTTP code (design doc DIV-06: the controller
  accepts an ``httpStatus`` argument and never uses it).

The point of this module is that a caller must never eyeball a response and
decide what happened. "Zero hits", "some shards failed" and "the cluster was
unreachable" all arrive as distinct statuses, because the skill's evidence rules
depend on telling them apart: ``no_rows`` is explicitly *not* evidence that data
is absent (``SKILL.md:43-44``).

Status vocabulary is the frozen one in :mod:`contract`; nothing new is invented
here. In particular an ES shard failure maps to ``truncated`` - the result is
incomplete - and the specific cause travels in a ``ES_SHARD_FAILURE`` warning
rather than in a new status value.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from . import contract
from .envelope import warning as _warning

#: Recognised HTTP-level failures for an ES call, mapped to a status.
_ES_HTTP_STATUS = {
    401: "denied",
    403: "denied",
    404: "failed",
    408: "timeout",
    429: "unavailable",
    500: "failed",
    502: "unavailable",
    503: "unavailable",
    504: "timeout",
}


# ============================================================================
# Elasticsearch
# ============================================================================


def normalize_es_response(payload: Mapping[str, Any] | None, *,
                          http_status: int | None = None,
                          transport_error: str | None = None) -> dict[str, Any]:
    """Normalize an ES search response.

    ``transport_error`` is for the case where no response arrived at all
    (connection refused, DNS failure) - the caller passes the message, and the
    result is ``unavailable`` rather than an empty hit list.

    Returns a dict with ``status``, ``hits``, ``total``, ``total_relation``,
    ``shards``, ``took_ms``, ``truncated``, ``warnings``.
    """
    warnings: list[dict[str, str]] = []

    if transport_error:
        return _es_result(
            "unavailable",
            warnings=[_warning(
                "ES_UNAVAILABLE",
                f"no response from Elasticsearch: {transport_error}",
            )],
        )

    if payload is None:
        return _es_result(
            "failed",
            warnings=[_warning("ES_EMPTY_RESPONSE", "Elasticsearch returned no body")],
        )

    # An error body carries no hits - report the failure, not zero results.
    if "error" in payload and not payload.get("hits"):
        error = payload["error"]
        message = (error.get("reason") if isinstance(error, Mapping) else None) or str(error)
        status = _ES_HTTP_STATUS.get(http_status or 0, "failed")
        return _es_result(status, warnings=[_warning(
            "ES_ERROR_BODY",
            f"Elasticsearch returned an error: {message}",
        )])

    if http_status and http_status >= 400:
        status = _ES_HTTP_STATUS.get(http_status, "failed")
        warnings.append(_warning(
            "ES_HTTP_ERROR",
            f"Elasticsearch responded with HTTP {http_status}",
        ))
        if not payload.get("hits"):
            return _es_result(status, warnings=warnings)

    shards = _es_shards(payload)
    hits_block = payload.get("hits") or {}
    raw_hits = hits_block.get("hits") or []
    total, relation = _es_total(hits_block.get("total"))

    hits = [_es_hit(hit) for hit in raw_hits]

    truncated = relation == "gte"

    if payload.get("timed_out"):
        warnings.append(_warning(
            "ES_TIMED_OUT",
            "the query timed out; results are incomplete",
        ))
        return _es_result("timeout", hits=hits, total=total, relation=relation,
                          shards=shards, truncated=True, warnings=warnings,
                          took_ms=payload.get("took"))

    if shards["failed"]:
        # Incomplete, but usable: the surviving shards did return data. Cause is
        # named in the warning so `truncated` is not read as a row limit.
        warnings.append(_warning(
            "ES_SHARD_FAILURE",
            f"{shards['failed']} of {shards['total']} shards failed; "
            "the result set is incomplete",
        ))
        return _es_result("truncated", hits=hits, total=total, relation=relation,
                          shards=shards, truncated=True, warnings=warnings,
                          took_ms=payload.get("took"))

    if truncated:
        warnings.append(_warning(
            "ES_TOTAL_IS_A_LOWER_BOUND",
            f"hits.total.relation is 'gte'; the real match count is at least {total}",
        ))
        return _es_result("truncated", hits=hits, total=total, relation=relation,
                          shards=shards, truncated=True, warnings=warnings,
                          took_ms=payload.get("took"))

    status = "no_rows" if not hits else "completed"
    if status == "no_rows":
        warnings.append(_warning(
            "NO_ROWS_IS_NOT_ABSENCE",
            "the query matched nothing. This does not mean the data does not "
            "exist - check the time window, the field mapping and the index pattern",
        ))

    return _es_result(status, hits=hits, total=total, relation=relation,
                      shards=shards, truncated=False, warnings=warnings,
                      took_ms=payload.get("took"))


def _es_result(status: str, *, hits: Iterable[dict] = (), total: int = 0,
               relation: str = "eq", shards: Mapping[str, int] | None = None,
               truncated: bool = False, warnings: Iterable[dict] = (),
               took_ms: Any = None) -> dict[str, Any]:
    normalized, status_warning = contract.normalize_query_status(status)
    warnings = list(warnings)
    if status_warning:
        warnings.append(status_warning)
    return {
        "status": normalized,
        "hits": list(hits),
        "total": total,
        "total_relation": relation,
        "shards": dict(shards or {"total": 0, "successful": 0, "failed": 0, "skipped": 0}),
        "took_ms": took_ms,
        "truncated": truncated,
        "did_run": contract.query_did_run(normalized),
        "warnings": warnings,
    }


def _es_shards(payload: Mapping[str, Any]) -> dict[str, int]:
    shards = payload.get("_shards") or {}
    return {
        "total": int(shards.get("total") or 0),
        "successful": int(shards.get("successful") or 0),
        "failed": int(shards.get("failed") or 0),
        "skipped": int(shards.get("skipped") or 0),
    }


def _es_total(raw: Any) -> tuple[int, str]:
    """Return ``(value, relation)``; ES 6 and earlier return a bare int."""
    if isinstance(raw, Mapping):
        return int(raw.get("value") or 0), str(raw.get("relation") or "eq")
    if isinstance(raw, int):
        return raw, "eq"
    return 0, "eq"


def _es_hit(hit: Mapping[str, Any]) -> dict[str, Any]:
    """Flatten one hit into ``{index, id, score, source, sort}``."""
    return {
        "index": hit.get("_index"),
        "id": hit.get("_id"),
        "score": hit.get("_score"),
        "source": hit.get("_source") or {},
        "sort": hit.get("sort"),
    }


def extract_log_ids(es_result: Mapping[str, Any]) -> list[str]:
    """Document ids from a normalized ES result, in hit order.

    Used to drive the action -> trace ``ids`` batch lookup: action.id == trace._id.
    """
    return [hit["id"] for hit in es_result.get("hits", []) if hit.get("id")]


# ============================================================================
# Java query service
# ============================================================================

#: Fields read from the service response. ``query_summary`` and
#: ``freshness_hint`` are absent from the real DTO (DIV-04/DIV-05), and
#: ``error.details`` does not exist (DIV-02) - so none of them is read here.
_DB_FIELDS = (
    "request_id",
    "investigation_id",
    "primary_datasource_id",
    "datasource_id",
    "datasource_role",
    "query_type",
    "columns",
    "rows",
    "row_count",
    "truncated",
    "execution_ms",
    "evidence_id",
)


def normalize_db_response(payload: Mapping[str, Any] | None, *,
                          http_status: int | None = None,
                          transport_error: str | None = None) -> dict[str, Any]:
    """Normalize a ``log-quest-query-service`` response.

    Branches on the body only. HTTP status is recorded for the audit trail but
    never used to decide the outcome, because the controller currently ignores
    it (DIV-06) - trusting it would mean inventing a contract the server does
    not honour.

    The server's ``evidence_id`` is passed through as an opaque string (DIV-07);
    it is never parsed, and never used as the skill-side evidence id.
    """
    warnings: list[dict[str, str]] = []

    if transport_error:
        return _db_result(
            "unavailable", warnings=[_warning(
                "DB_UNAVAILABLE",
                f"no response from the query service: {transport_error}",
            )],
            http_status=http_status,
        )

    if payload is None:
        return _db_result(
            "failed",
            warnings=[_warning("DB_EMPTY_RESPONSE",
                               "the query service returned no body")],
            http_status=http_status,
        )

    raw_status = payload.get("status")
    status, status_warning = contract.normalize_query_status(raw_status)
    if status_warning:
        warnings.append(status_warning)

    error = payload.get("error") or {}
    error_code, code_warning = contract.normalize_error_code(error.get("code"))
    if code_warning:
        warnings.append(code_warning)

    server_warnings = payload.get("warnings") or []
    for item in server_warnings:
        warnings.append(_warning("DB_SERVER_WARNING", str(item)))

    truncated = bool(payload.get("truncated"))
    if truncated and status in contract.QUERY_STATUS_SUCCEEDED:
        warnings.append(_warning(
            "DB_RESULT_TRUNCATED",
            "the server truncated the result set; conclusions resting on "
            "completeness must be downgraded",
        ))

    if status == "no_rows":
        warnings.append(_warning(
            "NO_ROWS_IS_NOT_ABSENCE",
            "the query succeeded and matched nothing. This does not mean the "
            "data does not exist - consider replication lag, soft deletes, "
            "tenant filtering and uncommitted transactions",
        ))

    if not contract.query_did_run(status) and not error_code:
        warnings.append(_warning(
            "DB_FAILED_WITHOUT_CODE",
            f"status {status!r} carries no error.code; the cause is unknown",
        ))

    return _db_result(
        status,
        error_code=error_code,
        error_message=error.get("message"),
        error_retryable=error.get("retryable"),
        warnings=warnings,
        http_status=http_status,
        payload=payload,
    )


def _db_result(status: str, *, error_code: str | None = None,
               error_message: Any = None, error_retryable: Any = None,
               warnings: Iterable[dict] = (), http_status: int | None = None,
               payload: Mapping[str, Any] | None = None) -> dict[str, Any]:
    payload = payload or {}
    result: dict[str, Any] = {field: payload.get(field) for field in _DB_FIELDS}
    result.update({
        "status": status,
        "did_run": contract.query_did_run(status),
        "rows": payload.get("rows") or [],
        "columns": payload.get("columns") or [],
        "row_count": payload.get("row_count"),
        "truncated": bool(payload.get("truncated")),
        "error": (
            {"code": error_code, "message": error_message, "retryable": error_retryable}
            if error_code else None
        ),
        "http_status": http_status,
        "warnings": list(warnings),
    })
    return result


def datasource_freshness(datasource_role: Any) -> dict[str, Any]:
    """Derive a freshness caveat from the datasource role.

    The design doc promises a ``freshness_hint`` field that the server does not
    send (DIV-05), so freshness is inferred from ``datasource_role`` alone - the
    one signal the response actually carries.
    """
    role = str(datasource_role).lower() if datasource_role else None
    if role == "replica":
        return {
            "role": role,
            "caveat": "read from a replica; replication lag may explain a "
                      "missing or stale row",
            "may_be_stale": True,
        }
    if role == "cache":
        return {
            "role": role,
            "caveat": "read from a cache; values may be expired",
            "may_be_stale": True,
        }
    if role == "primary":
        return {"role": role, "caveat": None, "may_be_stale": False}
    return {
        "role": role,
        "caveat": "datasource role unknown; freshness cannot be assessed",
        "may_be_stale": None,
    }


def rollup_db_statuses(results: Iterable[Mapping[str, Any]]) -> str:
    """Datasource-level rollup across several queries (see contract)."""
    return contract.rollup_query_status(
        result.get("status") for result in results
    )
