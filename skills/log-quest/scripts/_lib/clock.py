"""
Clock access, with an injection point for deterministic tests.

Why this is a module rather than ``datetime.now()`` calls scattered around:
the model does not know the real wall clock, so every timestamp the skill
records (``queried_at``, ``report_generated_at``, run metadata) would otherwise
be a guess. Scripts stamp them instead - and ``LQ_NOW`` lets tests pin the
clock so rendered output can be compared byte for byte.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

#: Overrides the clock with an ISO-8601 timestamp. Tests and golden-file
#: regeneration set this; production leaves it unset.
NOW_ENV_VAR = "LQ_NOW"


def parse_timestamp(raw: Any) -> datetime:
    """Parse an ISO-8601 timestamp, tolerating a trailing ``Z``.

    ``Z`` is accepted explicitly rather than relying on ``fromisoformat``
    support, which only arrived in Python 3.11.
    """
    text = str(raw).strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def now_utc() -> datetime:
    """Current UTC time, or the ``LQ_NOW`` override when set."""
    override = os.environ.get(NOW_ENV_VAR)
    if override:
        return parse_timestamp(override)
    return datetime.now(timezone.utc)


def iso_z(moment: datetime) -> str:
    """Render a datetime as ``YYYY-MM-DDTHH:MM:SSZ``.

    Deliberately second-precision: these are run metadata, not log timestamps,
    and dropping microseconds keeps golden-file diffs readable.
    """
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def now_iso() -> str:
    """Convenience: :func:`iso_z` applied to :func:`now_utc`."""
    return iso_z(now_utc())


def investigation_id_prefix(moment: datetime) -> str:
    """The ``inv-YYYYMMDD-`` prefix for a given moment."""
    return f"inv-{moment.astimezone(timezone.utc).strftime('%Y%m%d')}-"


def format_investigation_id(moment: datetime, ordinal: int) -> str:
    """Build an investigation id, e.g. ``inv-20261010-001``.

    The shape is fixed by contract.INVESTIGATION_ID_PATTERN; this function and
    that pattern are cross-checked by the tests.
    """
    if ordinal < 1:
        raise ValueError(f"investigation ordinal must be >= 1, got {ordinal!r}")
    return f"{investigation_id_prefix(moment)}{ordinal:03d}"
