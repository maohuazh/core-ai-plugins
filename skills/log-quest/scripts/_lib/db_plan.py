"""
Generate database query request bodies for the log-quest-query-service.

This module produces JSON request bodies that conform to the query service API
specification (see docs/contract-freeze.md and the Java service design). It does
not execute the requests - that is the channel layer's responsibility (curl /
core_ai http / MCP tool).

The request body includes:
- investigation_id: the investigation this query belongs to
- primary_datasource_id: the investigation context (not an authorization grant)
- datasource_id: the actual datasource to query
- source_log_id: the log that directly triggered this query (required)
- correlation_log_ids: related logs in the investigation context (optional)
- sql / pipeline / filter: the query statement
- parameters: bind parameters (SQL) or pipeline stages (MongoDB)
- timeout_ms, max_rows: query limits (optional)

The source_log_id is critical: it links the query to the evidence that motivated
it, enabling the audit trail "which query was triggered by which log".
"""

from __future__ import annotations

from typing import Any

from . import contract
from .envelope import VerbError


class DbPlanError(VerbError):
    """Raised when the request body cannot be generated."""


def plan_sql(
    *,
    investigation_id: str,
    primary_datasource_id: str,
    datasource_id: str,
    source_log_id: str,
    sql: str,
    parameters: dict[str, Any] | None = None,
    correlation_log_ids: list[str] | None = None,
    timeout_ms: int | None = None,
    max_rows: int | None = None,
) -> dict[str, Any]:
    """Build a SQL query request body.

    Args:
        investigation_id: the investigation ID (e.g. "inv-20261012-001")
        primary_datasource_id: the investigation context datasource
        datasource_id: the actual datasource to query
        source_log_id: the log ID that directly triggered this query (required)
        sql: the SQL query with named parameters (e.g. ":merchant_id")
        parameters: bind parameters mapping parameter names to values
        correlation_log_ids: related log IDs in the investigation context
        timeout_ms: query timeout in milliseconds
        max_rows: maximum number of rows to return

    Returns:
        A dict that can be serialized to JSON and POSTed to the query service.

    Raises:
        DbPlanError: if required fields are missing or invalid.
    """
    if not investigation_id:
        raise DbPlanError("INPUT_INVALID", "investigation_id is required")
    if not primary_datasource_id:
        raise DbPlanError("INPUT_INVALID", "primary_datasource_id is required")
    if not datasource_id:
        raise DbPlanError("INPUT_INVALID", "datasource_id is required")
    if not source_log_id:
        raise DbPlanError("INPUT_INVALID", "source_log_id is required")
    if not sql:
        raise DbPlanError("INPUT_INVALID", "sql is required")

    request: dict[str, Any] = {
        "investigation_id": investigation_id,
        "primary_datasource_id": primary_datasource_id,
        "datasource_id": datasource_id,
        "source_log_id": source_log_id,
        "sql": sql,
    }

    if parameters:
        request["parameters"] = parameters
    if correlation_log_ids:
        request["correlation_log_ids"] = correlation_log_ids
    if timeout_ms is not None:
        request["timeout_ms"] = timeout_ms
    if max_rows is not None:
        request["max_rows"] = max_rows

    return request


def plan_mongo_aggregate(
    *,
    investigation_id: str,
    primary_datasource_id: str,
    datasource_id: str,
    source_log_id: str,
    database: str,
    collection: str,
    pipeline: list[dict[str, Any]],
    correlation_log_ids: list[str] | None = None,
    timeout_ms: int | None = None,
    max_rows: int | None = None,
) -> dict[str, Any]:
    """Build a MongoDB aggregate query request body.

    Args:
        investigation_id: the investigation ID
        primary_datasource_id: the investigation context datasource
        datasource_id: the actual datasource to query
        source_log_id: the log ID that directly triggered this query (required)
        database: the MongoDB database name
        collection: the MongoDB collection name
        pipeline: the aggregation pipeline stages
        correlation_log_ids: related log IDs in the investigation context
        timeout_ms: query timeout in milliseconds
        max_rows: maximum number of rows to return

    Returns:
        A dict that can be serialized to JSON and POSTed to the query service.

    Raises:
        DbPlanError: if required fields are missing or invalid.
    """
    if not investigation_id:
        raise DbPlanError("INPUT_INVALID", "investigation_id is required")
    if not primary_datasource_id:
        raise DbPlanError("INPUT_INVALID", "primary_datasource_id is required")
    if not datasource_id:
        raise DbPlanError("INPUT_INVALID", "datasource_id is required")
    if not source_log_id:
        raise DbPlanError("INPUT_INVALID", "source_log_id is required")
    if not database:
        raise DbPlanError("INPUT_INVALID", "database is required")
    if not collection:
        raise DbPlanError("INPUT_INVALID", "collection is required")
    if not pipeline:
        raise DbPlanError("INPUT_INVALID", "pipeline is required")

    request: dict[str, Any] = {
        "investigation_id": investigation_id,
        "primary_datasource_id": primary_datasource_id,
        "datasource_id": datasource_id,
        "source_log_id": source_log_id,
        "database": database,
        "collection": collection,
        "pipeline": pipeline,
    }

    if correlation_log_ids:
        request["correlation_log_ids"] = correlation_log_ids
    if timeout_ms is not None:
        request["timeout_ms"] = timeout_ms
    if max_rows is not None:
        request["max_rows"] = max_rows

    return request


def plan_mongo_find(
    *,
    investigation_id: str,
    primary_datasource_id: str,
    datasource_id: str,
    source_log_id: str,
    database: str,
    collection: str,
    filter: dict[str, Any],
    projection: dict[str, Any] | None = None,
    sort: dict[str, Any] | None = None,
    correlation_log_ids: list[str] | None = None,
    timeout_ms: int | None = None,
    max_rows: int | None = None,
) -> dict[str, Any]:
    """Build a MongoDB find query request body.

    Args:
        investigation_id: the investigation ID
        primary_datasource_id: the investigation context datasource
        datasource_id: the actual datasource to query
        source_log_id: the log ID that directly triggered this query (required)
        database: the MongoDB database name
        collection: the MongoDB collection name
        filter: the query filter
        projection: fields to include/exclude in the result
        sort: sort order
        correlation_log_ids: related log IDs in the investigation context
        timeout_ms: query timeout in milliseconds
        max_rows: maximum number of rows to return

    Returns:
        A dict that can be serialized to JSON and POSTed to the query service.

    Raises:
        DbPlanError: if required fields are missing or invalid.
    """
    if not investigation_id:
        raise DbPlanError("INPUT_INVALID", "investigation_id is required")
    if not primary_datasource_id:
        raise DbPlanError("INPUT_INVALID", "primary_datasource_id is required")
    if not datasource_id:
        raise DbPlanError("INPUT_INVALID", "datasource_id is required")
    if not source_log_id:
        raise DbPlanError("INPUT_INVALID", "source_log_id is required")
    if not database:
        raise DbPlanError("INPUT_INVALID", "database is required")
    if not collection:
        raise DbPlanError("INPUT_INVALID", "collection is required")
    if not isinstance(filter, dict):
        raise DbPlanError("INPUT_INVALID", "filter must be a dict")

    request: dict[str, Any] = {
        "investigation_id": investigation_id,
        "primary_datasource_id": primary_datasource_id,
        "datasource_id": datasource_id,
        "source_log_id": source_log_id,
        "database": database,
        "collection": collection,
        "filter": filter,
    }

    if projection:
        request["projection"] = projection
    if sort:
        request["sort"] = sort
    if correlation_log_ids:
        request["correlation_log_ids"] = correlation_log_ids
    if timeout_ms is not None:
        request["timeout_ms"] = timeout_ms
    if max_rows is not None:
        request["max_rows"] = max_rows

    return request
