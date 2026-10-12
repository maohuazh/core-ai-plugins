"""
Investigation run directory: the durable state a multi-turn investigation needs.

An investigation spans many turns and many verbs. Without persisted state,
re-running a verb would re-mint evidence ids, lose history and make the report
unverifiable. The layout is::

    .logquest/                      <- run root (created by `init`)
      current                       <- pointer file: name of the active run
      inv-20261010-001/             <- one directory per investigation
        state.json                  <- ids, phase status, evidence registry
        raw/                        <- verbatim ES/DB responses (the forensic base)
        derived/                    <- parsed artefacts (timeline, chain, trace)

Two properties this buys, both directly tested:

* **Idempotent evidence.** ``allocate_evidence`` keys on
  ``(kind, source, document_id)``, so collecting the same document twice yields
  the same ``evidence_id``. Without this, every re-run would inflate
  evidence_index and break the report's ``href="#ev-log-001"`` anchors.
* **Untrusted text never reaches the model.** Raw log bodies land in ``raw/``;
  only parsed structure lives in ``derived/``. That is a structural defence
  against prompt injection, and stronger than asking the model to ignore
  instructions found in a log.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Sequence

from . import clock, contract
from .envelope import VerbError

RUN_ROOT_DIRNAME = ".logquest"
CURRENT_POINTER_NAME = "current"
STATE_FILENAME = "state.json"
RAW_DIRNAME = "raw"
DERIVED_DIRNAME = "derived"

STATE_VERSION = 1

PHASES = contract.PHASE_KEYS

_ID_ORDINAL_PATTERN = re.compile(r"^inv-(\d{8})-(\d{3})$")


class RunDirError(VerbError):
    """Raised for run-directory problems the CLI turns into an envelope."""


# ============================================================================
# Root and pointer handling
# ============================================================================


def run_root(start: Path | None = None) -> Path:
    """The ``.logquest`` directory, defaulting to one in the current directory."""
    base = Path(start) if start is not None else Path.cwd()
    return base / RUN_ROOT_DIRNAME


def _pointer_path(root: Path) -> Path:
    return root / CURRENT_POINTER_NAME


def read_current(root: Path) -> str | None:
    """Name of the active run, or None when no pointer has been written."""
    pointer = _pointer_path(root)
    if not pointer.exists():
        return None
    name = pointer.read_text(encoding="utf-8").strip()
    return name or None


def set_current(root: Path, run_path: Path) -> None:
    """Point the run root at a run directory."""
    root.mkdir(parents=True, exist_ok=True)
    _pointer_path(root).write_text(run_path.name + "\n", encoding="utf-8")


def resolve_run(run_arg: str | None, run_root_dir: Path | None = None) -> Path:
    """Resolve which run directory a verb should operate on.

    ``run_root_dir`` is the run root itself (the ``.logquest`` directory), NOT a
    base directory to append ``.logquest`` to - use :func:`run_root` for the
    latter. Explicit ``--run`` wins; otherwise the ``current`` pointer decides.
    Never silently creates anything: a missing run is an error the caller sees.
    """
    if run_arg:
        path = Path(run_arg).expanduser().resolve()
        if not (path / STATE_FILENAME).exists():
            raise RunDirError(
                "RUN_NOT_FOUND",
                f"no {STATE_FILENAME} in {path}; run `init` first or pass a valid --run",
            )
        return path

    base = Path(run_root_dir).expanduser().resolve() if run_root_dir else run_root()
    name = read_current(base)
    if not name:
        raise RunDirError(
            "RUN_NOT_FOUND",
            f"no active run under {base}; run `init` first or pass --run",
        )

    path = base / name
    if not (path / STATE_FILENAME).exists():
        raise RunDirError(
            "RUN_NOT_FOUND",
            f"pointer {base / CURRENT_POINTER_NAME} names {name!r} "
            f"but {path / STATE_FILENAME} does not exist",
        )
    return path


def next_investigation_id(root: Path, moment: datetime | None = None) -> str:
    """Mint the next ``inv-YYYYMMDD-NNN`` for the day of ``moment``.

    The ordinal is derived from what is already on disk, so ids stay unique and
    readable without a central counter.
    """
    moment = moment or clock.now_utc()
    prefix = clock.investigation_id_prefix(moment)

    highest = 0
    if root.exists():
        for child in root.iterdir():
            if not child.is_dir():
                continue
            match = _ID_ORDINAL_PATTERN.match(child.name)
            if match and child.name.startswith(prefix):
                highest = max(highest, int(match.group(2)))

    return clock.format_investigation_id(moment, highest + 1)


# ============================================================================
# The run directory itself
# ============================================================================


class RunDir:
    """A loaded investigation run: its directory plus its mutable state."""

    def __init__(self, path: Path, state: dict[str, Any]):
        self.path = Path(path)
        self.state = state

    # -- properties ---------------------------------------------------------

    @property
    def investigation_id(self) -> str:
        return self.state["investigation_id"]

    @property
    def raw_dir(self) -> Path:
        return self.path / RAW_DIRNAME

    @property
    def derived_dir(self) -> Path:
        return self.path / DERIVED_DIRNAME

    # -- construction -------------------------------------------------------

    @classmethod
    def create(cls, root: Path, investigation_id: str | None = None,
               environment: str | None = None,
               moment: datetime | None = None) -> "RunDir":
        """Create a new run directory. Refuses to clobber an existing one.

        The root is canonicalised once, here, so that paths produced by
        different verbs compare equal (macOS resolves /var to /private/var).
        """
        moment = moment or clock.now_utc()
        root = Path(root).expanduser().resolve()
        investigation_id = investigation_id or next_investigation_id(root, moment)

        if not re.match(contract.INVESTIGATION_ID_PATTERN, investigation_id):
            raise RunDirError(
                "INPUT_INVALID",
                f"investigation_id {investigation_id!r} does not match "
                f"{contract.INVESTIGATION_ID_PATTERN}",
            )

        path = root / investigation_id
        if path.exists():
            raise RunDirError(
                "RUN_EXISTS",
                f"{path} already exists; pick another id or remove it explicitly",
            )

        stamp = clock.iso_z(moment)
        state: dict[str, Any] = {
            "state_version": STATE_VERSION,
            "contract_version": contract.CONTRACT_VERSION,
            "investigation_id": investigation_id,
            "created_at": stamp,
            "updated_at": stamp,
            "environment": environment,
            "primary_datasource_id": None,
            "phase_status": {phase: "not_started" for phase in PHASES},
            "evidence": {},
            "evidence_keys": {},
            "evidence_order": [],
            "evidence_seq": {kind: 0 for kind in contract.LOCAL_EVIDENCE_KINDS},
            "warnings": [],
            "limitations": [],
            "field_mapping": None,
        }

        run = cls(path, state)
        run.raw_dir.mkdir(parents=True, exist_ok=True)
        run.derived_dir.mkdir(parents=True, exist_ok=True)
        run.save()
        set_current(root, path)
        return run

    @classmethod
    def load(cls, path: Path) -> "RunDir":
        """Load an existing run directory."""
        path = Path(path)
        state_path = path / STATE_FILENAME
        if not state_path.exists():
            raise RunDirError("RUN_NOT_FOUND", f"no {STATE_FILENAME} in {path}")

        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise RunDirError(
                "SCHEMA_INVALID", f"{state_path} is not valid JSON: {exc}"
            ) from exc

        return cls(path, state)

    # -- persistence --------------------------------------------------------

    def save(self) -> None:
        """Write state.json atomically enough for our purposes (tmp + rename)."""
        self.state["updated_at"] = clock.now_iso()
        self.path.mkdir(parents=True, exist_ok=True)
        target = self.path / STATE_FILENAME
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps(self.state, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        tmp.replace(target)

    # -- phases -------------------------------------------------------------

    def set_phase(self, phase: str, status: str) -> None:
        """Record a phase outcome.

        ``status`` is validated against the contract so a typo cannot silently
        produce a phase state nothing understands.
        """
        if phase not in PHASES:
            raise RunDirError("INPUT_INVALID",
                              f"unknown phase {phase!r}; expected one of {list(PHASES)}")
        if status not in contract.STAGE_STATUS:
            raise RunDirError(
                "INPUT_INVALID",
                f"unknown stage status {status!r}; expected one of "
                f"{list(contract.STAGE_STATUS)}",
            )
        self.state["phase_status"][phase] = status

    def phases_not_completed(self) -> list[tuple[str, str]]:
        """Phases that are not in a terminal success state."""
        return [
            (phase, self.state["phase_status"].get(phase, "not_started"))
            for phase in PHASES
            if self.state["phase_status"].get(phase) not in ("completed", "skipped")
        ]

    # -- evidence -----------------------------------------------------------

    @staticmethod
    def _evidence_key(kind: str, source: str, document_id: str) -> str:
        return f"{kind}|{source}|{document_id}"

    def allocate_evidence(self, kind: str, source: str, document_id: str, *,
                          status: str = "completed",
                          observed_at: str | None = None,
                          datasource_id: str | None = None,
                          datasource_role: str | None = None,
                          note: str | None = None,
                          moment: datetime | None = None) -> tuple[str, bool]:
        """Return ``(evidence_id, created)`` for a piece of evidence.

        Idempotent on ``(kind, source, document_id)``: collecting the same
        document again returns the original id and leaves state untouched.
        """
        if kind not in contract.LOCAL_EVIDENCE_KINDS:
            raise RunDirError(
                "INPUT_INVALID",
                f"unknown evidence kind {kind!r}; expected one of "
                f"{list(contract.LOCAL_EVIDENCE_KINDS)}",
            )

        key = self._evidence_key(kind, source, document_id)
        existing = self.state["evidence_keys"].get(key)
        if existing:
            return existing, False

        seq = int(self.state["evidence_seq"].get(kind, 0)) + 1
        self.state["evidence_seq"][kind] = seq
        evidence_id = contract.local_evidence_id(kind, seq)

        self.state["evidence"][evidence_id] = {
            "evidence_id": evidence_id,
            "kind": kind,
            "source": source,
            "document_id": document_id,
            "status": status,
            "observed_at": observed_at,
            "queried_at": clock.iso_z(moment or clock.now_utc()),
            "datasource_id": datasource_id,
            "datasource_role": datasource_role,
            "note": note,
        }
        self.state["evidence_keys"][key] = evidence_id
        self.state["evidence_order"].append(evidence_id)
        return evidence_id, True

    def evidence_entry(self, evidence_id: str) -> dict[str, Any] | None:
        return self.state["evidence"].get(evidence_id)

    def evidence_ids(self) -> list[str]:
        """Evidence ids in allocation order."""
        return list(self.state["evidence_order"])

    def require_evidence(self, evidence_id: str) -> dict[str, Any]:
        """Fetch an evidence entry, raising when it does not exist."""
        entry = self.evidence_entry(evidence_id)
        if entry is None:
            raise RunDirError(
                "EVIDENCE_NOT_FOUND",
                f"{evidence_id!r} is not registered in this run; "
                f"known ids: {self.evidence_ids()[:10]}",
            )
        return entry

    # -- warnings -----------------------------------------------------------

    def record_warnings(self, warnings: Iterable[dict]) -> None:
        """Append warnings to run state so `status` and the report can show them."""
        for item in warnings:
            if item not in self.state["warnings"]:
                self.state["warnings"].append(item)

    # -- limitations --------------------------------------------------------

    def add_limitation(self, limitation: dict[str, Any]) -> None:
        """Append a limitation to run state so the report can show it.

        Limitations record things like failed database queries, missing data,
        or incomplete investigations that should be disclosed in the report.
        """
        self.state.setdefault("limitations", []).append(limitation)

    def get_limitations(self) -> list[dict[str, Any]]:
        """Return all recorded limitations."""
        return list(self.state.get("limitations", []))

    # -- artefacts ----------------------------------------------------------

    def raw_path(self, name: str) -> Path:
        return self.raw_dir / name

    def derived_path(self, name: str) -> Path:
        return self.derived_dir / name

    def write_raw(self, name: str, payload: Any) -> Path:
        """Persist a verbatim upstream response under ``raw/``."""
        return self._write(self.raw_path(name), payload)

    def write_derived(self, name: str, payload: Any) -> Path:
        """Persist parsed structure under ``derived/``."""
        return self._write(self.derived_path(name), payload)

    def read_derived(self, name: str) -> Any:
        path = self.derived_path(name)
        if not path.exists():
            raise RunDirError("RUN_NOT_FOUND", f"{path} does not exist")
        return json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def _write(path: Path, payload: Any) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(payload, (dict, list)):
            text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
        else:
            text = str(payload)
            if not text.endswith("\n"):
                text += "\n"
        path.write_text(text, encoding="utf-8")
        return path

    # -- summary ------------------------------------------------------------

    def summary(self, *, include_phase_detail: bool = False) -> dict[str, Any]:
        """Compact, JSON-safe view of the run.

        Phase detail is opt-in: `init` has nothing interesting to say about ten
        untouched phases, and a wall of ``not_started`` trains the reader to
        skim past the field that matters later.
        """
        pending = self.phases_not_completed()
        summary: dict[str, Any] = {
            "investigation_id": self.investigation_id,
            "run": str(self.path),
            "created_at": self.state["created_at"],
            "updated_at": self.state["updated_at"],
            "environment": self.state["environment"],
            "primary_datasource_id": self.state["primary_datasource_id"],
            "next_phase": (
                {"phase": pending[0][0], "status": pending[0][1]} if pending else None
            ),
            "phases_pending_count": len(pending),
            "stage_status_counts": summarise_statuses(
                self.state["phase_status"].values()
            ),
            "evidence_count": len(self.state["evidence_order"]),
            "evidence_by_kind": {
                kind: sum(1 for eid in self.state["evidence_order"]
                          if self.state["evidence"][eid]["kind"] == kind)
                for kind in contract.LOCAL_EVIDENCE_KINDS
                if any(self.state["evidence"][eid]["kind"] == kind
                       for eid in self.state["evidence_order"])
            },
            "warning_count": len(self.state["warnings"]),
            "field_mapping_loaded": bool(self.state["field_mapping"]),
        }
        if include_phase_detail:
            summary["phase_status"] = dict(self.state["phase_status"])
            summary["phases_pending"] = [
                {"phase": phase, "status": status} for phase, status in pending
            ]
        return summary


def summarise_statuses(statuses: Sequence[str]) -> dict[str, int]:
    """Count stage statuses - used by `status` to show progress at a glance."""
    counts: dict[str, int] = {}
    for status in statuses:
        counts[status] = counts.get(status, 0) + 1
    return counts
