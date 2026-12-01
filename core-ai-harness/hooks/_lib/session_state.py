"""Gate reminders only; does not orchestrate model reviews or approvals."""

from __future__ import annotations

import fcntl
import json
import os
import tempfile
from pathlib import Path

from . import Finding


def state_path(session_id: str) -> Path:
    name = session_id.replace("/", "").replace("\\", "").replace("..", "") or "unknown"
    return Path(os.environ.get("CORE_AI_HARNESS_STATE_DIR", "/tmp/core-ai-harness")) / f"{name}.json"


def read_gate_state(session_id: str) -> dict:
    path = state_path(session_id)
    return json.loads(path.read_text()) if path.exists() else {}


def _relative(file: str, root: Path) -> str:
    path = Path(file)
    try:
        return path.resolve().relative_to(root).as_posix() if path.is_absolute() else path.as_posix()
    except ValueError:
        return str(path.resolve())


def update_gate_state(
    session_id: str, project_root: Path, files: list[str], findings: list[Finding],
    statuses: dict[str, str], config: dict, *, full_scan: bool = False,
) -> None:
    """Clear only successfully checked file/gate pairs, under a process lock.

    Skipped/failed checks cannot erase existing findings. Build/config failures
    belong to the project, while source scan failures belong to scanned files.
    """
    path = state_path(session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    root = project_root.resolve()
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = read_gate_state(session_id)
        if state.get("version") != 2:
            state = {"version": 2, "projects": {}, "legacy_pending_errors": state.get("pending_errors", 0)}
        project = state["projects"].setdefault(str(root), {})
        for gate in ("config", "scope"):
            if gate not in statuses and statuses:
                project.get("@project", {}).pop(gate, None)
        for gate, status in statuses.items():
            if status == "not_run":
                continue
            targets = ["@project"] if gate in ("build", "config", "scope") else [
                _relative(file, root) for file in files
            ]
            for target in targets:
                checks = project.setdefault(target, {})
                previous = checks.get(gate, {})
                count = sum(
                    1 for finding in findings
                    if finding.gate == gate and finding.severity == "ERROR"
                    and (not finding.file or _relative(finding.file, root) == target)
                )
                required = config.get("gates", {}).get(gate, {}).get("required", False)
                if status == "ok":
                    checks[gate] = {"errors": count, "incomplete": False}
                else:
                    checks[gate] = {
                        "errors": max(count, previous.get("errors", 0)),
                        "incomplete": status == "error" or required or previous.get("incomplete", False),
                    }
                if not checks[gate]["errors"] and not checks[gate]["incomplete"]:
                    checks.pop(gate)
        if full_scan and statuses and all(status == "ok" for status in statuses.values()):
            state["legacy_pending_errors"] = 0
        if full_scan:
            for file in list(project):
                if file != "@project" and not (root / file).is_file():
                    del project[file]
        for file in list(project):
            if not project[file]:
                del project[file]
        checks = [check for p in state["projects"].values() for file in p.values() for check in file.values()]
        state["pending_errors"] = state.get("legacy_pending_errors", 0) + sum(check["errors"] for check in checks)
        state["incomplete_checks"] = sum(bool(check["incomplete"]) for check in checks)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as output:
                temporary = Path(output.name)
                json.dump(state, output, ensure_ascii=False)
            os.replace(temporary, path)
        finally:
            if temporary and temporary.exists():
                temporary.unlink()
