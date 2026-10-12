"""
Parse a trace document's ``content`` field into structured fact.

Why this replaced three documents
---------------------------------
The repo carried three mutually inconsistent parsing specs and none of them
worked against the example shipped beside them:

* ``references/log-field-schema.md:365-369`` - a regex table whose request-id
  pattern ``id=([A-F0-9]+)`` also matches the ``correlation-id=`` and
  ``ref-id=`` request headers, and whose exception pattern
  ``ERROR \\[(.+?)\\] ...`` cannot match the real line (the logger name sits
  between ``ERROR`` and the bracket).
* ``log-structure-analysis.md:214-275`` - a JS ``parseTraceContent`` with the
  same ``line.includes('id=')`` ambiguity, plus ``else if (line.includes('ERROR'))``
  which treats any line merely containing ERROR as the exception and drops the
  stack trace.
* ``examples/input-error-log.json`` - the data those specs were supposed to read.

So this module is written against the data, and the example is its regression
fixture (tests/test_parse_trace.py). Where a spec and the data disagree, the
data wins.

Design notes
------------
* Lines are split into ``<elapsed> [LEVEL] <logger> - <message>`` first, and
  every pattern anchors at the **start of the message**. That is what makes
  ``id=`` unambiguous: the header line's message begins with
  ``[request:header]``, so it can never be mistaken for the request id.
* Continuation lines (stack frames) attach to the entry that precedes them.
* A field the log does not carry becomes ``None`` plus a warning. Nothing is
  inferred - the skill's rule is that a missing field is ``missing``, never a
  guess.

Output is plain dict/list so it round-trips through JSON unchanged.
"""

from __future__ import annotations

import json
import re
from typing import Any, Iterator

#: Fields the parser tries to fill. Anything still None afterwards is reported
#: as missing rather than silently omitted.
TRACE_FIELDS = (
    "request_id",
    "timestamp",
    "thread",
    "http_delay",
    "method",
    "request_url",
    "headers",
    "request_body",
    "context",
    "sql_queries",
    "exception",
    "response",
)

#: ``00:00.004912411 ERROR c.f.i.log.LogManager - message``
#: The level token is optional: most lines carry only elapsed + logger.
_LINE_PATTERN = re.compile(
    r"^(?P<elapsed>\d{2}:\d{2}\.\d+)"
    r"\s+(?:(?P<level>[A-Z]{3,})\s+)?"
    r"(?P<logger>\S+)"
    r"\s+-\s?"
    r"(?P<message>.*)$"
)

_RE_ID = re.compile(r"^id=(?P<id>[A-Za-z0-9]+)$")
_RE_DATE = re.compile(r"^date=(?P<date>.+)$")
_RE_THREAD = re.compile(r"^thread=(?P<thread>.+)$")
_RE_HTTP_DELAY = re.compile(r"^httpDelay=(?P<delay>\d+)$")
_RE_ELAPSED = re.compile(r"^elapsed=(?P<elapsed>\d+)$")

_RE_REQUEST = re.compile(
    r"^\[request\]\s*method=(?P<method>\S+?),\s*requestURL=(?P<url>\S+)$"
)
_RE_REQUEST_BODY = re.compile(r"^\[request\]\s*body=(?P<body>.*)$", re.S)
_RE_REQUEST_HEADER = re.compile(r"^\[request:header\]\s*(?P<name>[^=]+)=(?P<value>.*)$")

_RE_CONTEXT = re.compile(r"^\[context\]\s*(?P<body>.+)$")
_CONTEXT_PAIR = re.compile(r"([A-Za-z_][\w.]*)=([^,\s]+)")

_RE_PATH_PATTERN = re.compile(r"^pathPattern=(?P<path>.+)$")
_RE_ACTION = re.compile(r"^action=(?P<action>.+)$")
_RE_CONTROLLER = re.compile(r"^controller=(?P<controller>.+)$")

#: ``selectOne, sql=<sql> , params=[a, b], returnedRows=0, elapsed=4309781``
#: The non-greedy sql group plus the anchored ``params=[`` keeps commas inside
#: the statement (including ``COUNT(*), COUNT(DISTINCT x)``) from truncating it.
_RE_SQL = re.compile(
    r"^(?P<operation>\w+),\s*sql=(?P<sql>.+?)\s*,\s*params=\[(?P<params>.*?)\]"
    r",\s*returnedRows=(?P<rows>\d+),\s*elapsed=(?P<elapsed>\d+)\s*$"
)

_RE_RESPONSE_STATUS = re.compile(r"^\[response\]\s*statusCode=(?P<code>\d+)$")
_RE_RESPONSE_BODY = re.compile(r"^\[response\]\s*body=(?P<body>.*)$", re.S)
_RE_RESPONSE_HEADER = re.compile(
    r"^\[response:header\]\s*(?P<name>[^=]+)=(?P<value>.*)$"
)

#: ``[core.framework.db.UncheckedSQLException] Unknown column 'channel' in
#: 'where clause', sqlState=42S22, errorCode=1054``
_RE_EXCEPTION = re.compile(
    r"^\[(?P<type>[^\]]+)\]\s*(?P<message>.*?)"
    r"(?:,\s*sqlState=(?P<state>[^,\s]+))?"
    r"(?:,\s*errorCode=(?P<code>\d+))?\s*$"
)

#: Fallback for logs whose ERROR line carries no level token.
_RE_EXCEPTION_TYPE_HINT = re.compile(r"^\[[\w.$]*(?:Exception|Error|Throwable)\]")

_RE_CAUSED_BY = re.compile(r"^Caused by:\s*(?P<type>[\w.$]+)")

_HTTP_BEGIN = "=== http begin ==="
_HTTP_END = "=== http end ==="


def _warning(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message}


def _iter_entries(content: str) -> Iterator[dict[str, Any]]:
    """Yield ``{elapsed, level, logger, message, continuation}`` per log entry.

    Continuation lines - stack frames and ``Caused by:`` lines - belong to the
    entry above them and are collected rather than parsed as standalone lines.
    """
    current: dict[str, Any] | None = None

    for raw_line in content.splitlines():
        match = _LINE_PATTERN.match(raw_line)
        if match:
            if current is not None:
                yield current
            current = {
                "elapsed": match.group("elapsed"),
                "level": match.group("level"),
                "logger": match.group("logger"),
                "message": match.group("message"),
                "continuation": [],
            }
        elif current is not None:
            current["continuation"].append(raw_line)
        # Lines before the first timestamped entry are dropped: without an
        # entry to attach them to there is nothing meaningful to record.

    if current is not None:
        yield current


def _parse_params(raw: str) -> list[str]:
    """Split a ``params=[a, b, c]`` body. Empty body yields an empty list."""
    raw = raw.strip()
    if not raw:
        return []
    return [part.strip() for part in raw.split(",")]


def _parse_context(body: str) -> dict[str, str]:
    """Parse ``[context] key=value, key=value`` into a mapping."""
    return {name: value for name, value in _CONTEXT_PAIR.findall(body)}


def _maybe_json(raw: str) -> tuple[Any, bool]:
    """Return ``(value, parsed)``; ``parsed`` is False when the body is not JSON."""
    text = raw.strip()
    if not text:
        return None, False
    try:
        return json.loads(text), True
    except json.JSONDecodeError:
        return raw, False


def parse_content(content: str) -> dict[str, Any]:
    """Parse a trace ``content`` string into structured fact plus warnings.

    Returns a dict with the keys in :data:`TRACE_FIELDS`, plus ``fields_missing``,
    ``entry_count``, ``unparsed_entry_count`` and ``warnings``.
    """
    if content is None:
        content = ""

    result: dict[str, Any] = {field: None for field in TRACE_FIELDS}
    result.update({
        "headers": {},
        "context": {},
        "sql_queries": [],
        "response": None,
        "exception": None,
        "elapsed_ns": None,
        "action": None,
        "path_pattern": None,
        "controller": None,
    })

    warnings: list[dict[str, str]] = []
    response: dict[str, Any] = {"status_code": None, "headers": {}, "body": None}
    saw_response = False
    exception_stack: list[str] = []
    caused_by: list[str] = []
    entry_count = 0
    unparsed_count = 0
    saw_begin = False
    saw_end = False
    body_not_json: list[str] = []

    for entry in _iter_entries(content):
        entry_count += 1
        message = entry["message"]

        if message == _HTTP_BEGIN:
            saw_begin = True
            continue
        if message == _HTTP_END:
            saw_end = True
            continue

        # --- exception: level-based, with a type-hint fallback -------------
        is_error = entry["level"] == "ERROR" or bool(
            _RE_EXCEPTION_TYPE_HINT.match(message)
        )
        if is_error:
            match = _RE_EXCEPTION.match(message)
            if match:
                # Continuation lines of an ERROR entry are its stack frames.
                exception_stack = list(entry["continuation"])
                caused_by = [
                    caused.group("type")
                    for line in exception_stack
                    if (caused := _RE_CAUSED_BY.match(line.strip()))
                ]
                result["exception"] = {
                    "type": match.group("type"),
                    "message": (match.group("message") or "").strip(),
                    "sql_state": match.group("state"),
                    "error_code": (int(match.group("code"))
                                   if match.group("code") else None),
                }
            else:
                unparsed_count += 1
            continue

        # --- request id (anchored, so headers cannot match) ---------------
        match = _RE_ID.match(message)
        if match:
            result["request_id"] = match.group("id")
            continue

        match = _RE_DATE.match(message)
        if match:
            result["timestamp"] = match.group("date").strip()
            continue

        match = _RE_THREAD.match(message)
        if match:
            result["thread"] = match.group("thread").strip()
            continue

        match = _RE_HTTP_DELAY.match(message)
        if match:
            result["http_delay"] = int(match.group("delay"))
            continue

        match = _RE_ELAPSED.match(message)
        if match:
            result["elapsed_ns"] = int(match.group("elapsed"))
            continue

        match = _RE_REQUEST.match(message)
        if match:
            result["method"] = match.group("method")
            result["request_url"] = match.group("url")
            continue

        match = _RE_REQUEST_HEADER.match(message)
        if match:
            result["headers"][match.group("name").strip()] = match.group("value").strip()
            continue

        match = _RE_REQUEST_BODY.match(message)
        if match:
            body, parsed = _maybe_json(match.group("body"))
            result["request_body"] = body
            if not parsed:
                body_not_json.append("request body")
            continue

        match = _RE_CONTEXT.match(message)
        if match:
            result["context"].update(_parse_context(match.group("body")))
            continue

        match = _RE_SQL.match(message)
        if match:
            result["sql_queries"].append({
                "operation": match.group("operation"),
                "sql": match.group("sql").strip(),
                "params": _parse_params(match.group("params")),
                "returned_rows": int(match.group("rows")),
                "elapsed_ns": int(match.group("elapsed")),
            })
            continue

        match = _RE_RESPONSE_STATUS.match(message)
        if match:
            response["status_code"] = int(match.group("code"))
            saw_response = True
            continue

        match = _RE_RESPONSE_HEADER.match(message)
        if match:
            response["headers"][match.group("name").strip()] = match.group("value").strip()
            saw_response = True
            continue

        match = _RE_RESPONSE_BODY.match(message)
        if match:
            body, parsed = _maybe_json(match.group("body"))
            response["body"] = body
            if not parsed:
                body_not_json.append("response body")
            saw_response = True
            continue

        match = _RE_PATH_PATTERN.match(message)
        if match:
            result["path_pattern"] = match.group("path").strip()
            continue

        match = _RE_ACTION.match(message)
        if match:
            result["action"] = match.group("action").strip()
            continue

        match = _RE_CONTROLLER.match(message)
        if match:
            result["controller"] = match.group("controller").strip()
            continue

        if message.strip():
            unparsed_count += 1

    if saw_response or response["headers"] or response["body"] is not None:
        result["response"] = response

    if result["exception"] is not None:
        result["exception"]["stack_trace"] = "\n".join(exception_stack)
        result["exception"]["caused_by"] = caused_by

    # --- honesty about what the log did not contain -----------------------
    result["fields_missing"] = [
        field for field in TRACE_FIELDS
        if result.get(field) in (None, {}, [])
    ]

    if entry_count == 0:
        warnings.append(_warning(
            "TRACE_UNPARSEABLE",
            "no log entries matched the expected '<elapsed> [LEVEL] <logger> - <message>' shape",
        ))
    if not saw_begin or not saw_end:
        warnings.append(_warning(
            "TRACE_MARKERS_ABSENT",
            "the '=== http begin ===' / '=== http end ===' markers were not both "
            "present; the content may be truncated",
        ))
    for field in result["fields_missing"]:
        warnings.append(_warning(
            "TRACE_FIELD_MISSING",
            f"{field} was not present in the trace content; left as null rather "
            "than inferred",
        ))
    for what in body_not_json:
        warnings.append(_warning(
            "TRACE_BODY_NOT_JSON",
            f"{what} is not valid JSON; kept verbatim as a string",
        ))
    if unparsed_count:
        warnings.append(_warning(
            "TRACE_LINE_UNPARSED",
            f"{unparsed_count} entry/entries did not match any known pattern; "
            "this parser may be behind the log format",
        ))

    result["entry_count"] = entry_count
    result["unparsed_entry_count"] = unparsed_count
    result["warnings"] = warnings
    return result


def parse_document(source: dict[str, Any]) -> dict[str, Any]:
    """Parse a trace index document (``_source`` or the whole hit).

    ``_id`` is authoritative for the request id when the content does not carry
    one, because action.id == trace._id by construction.
    """
    if "_source" in source:
        document_id = source.get("_id")
        body = source["_source"]
    else:
        document_id = source.get("_id")
        body = source

    parsed = parse_content(body.get("content") or "")
    parsed["document_id"] = document_id
    parsed["app"] = body.get("app")
    parsed["result"] = body.get("result")
    parsed["error_code_declared"] = body.get("error_code")

    if parsed["request_id"] is None and document_id:
        parsed["request_id"] = document_id
        parsed["request_id_source"] = "trace._id"
    else:
        parsed["request_id_source"] = "content"

    return parsed
