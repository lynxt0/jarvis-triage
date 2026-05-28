"""Main executor loop. Reads approved proposals, dispatches, moves files."""
from __future__ import annotations

import fcntl
import sys
import traceback
from pathlib import Path
from typing import Any, Callable

from jarvis import config
from jarvis.executors import append, event, project
from jarvis.parser import load_proposal

_Executor = Callable[[dict[str, Any], Path], None]

_DISPATCH_ATTRS: dict[str, tuple[Any, str]] = {
    "event": (event, "execute"),
    "task": (append, "execute_task"),
    "project": (project, "execute"),
    "shopping": (append, "execute_shopping"),
    "question": (append, "execute_question"),
    "resource": (append, "execute_resource"),
}


def _get_executor(ptype: str) -> _Executor | None:
    entry = _DISPATCH_ATTRS.get(ptype)
    if entry is None:
        return None
    mod, attr = entry
    return getattr(mod, attr)


def run_one(path: Path, vault: Path) -> None:
    """Process a single Pending proposal. Moves to Done/ or Failed/ by outcome.

    Caller is responsible for ensuring Done/ and Failed/ exist. Files whose
    `status:` is not "approved" are left untouched (returning silently).
    """
    failed = vault / "_Jarvis/Proposed/Failed"
    done = vault / "_Jarvis/Proposed/Done"

    if path.name.endswith(".error.md"):
        return
    try:
        meta, _body = load_proposal(path)
    except Exception as exc:
        _quarantine(path, failed, exc)
        return
    if meta.get("status") != "approved":
        return
    ptype = meta.get("type")
    executor = _get_executor(ptype)
    if executor is None:
        _quarantine(path, failed, ValueError(f"unknown proposal type: {ptype!r}"))
        return
    try:
        executor(meta, vault)
    except Exception as exc:
        _quarantine(path, failed, exc)
        return
    path.rename(done / path.name)


def run_once(vault: Path) -> None:
    pending = vault / "_Jarvis/Proposed/Pending"
    done = vault / "_Jarvis/Proposed/Done"
    failed = vault / "_Jarvis/Proposed/Failed"
    done.mkdir(parents=True, exist_ok=True)
    failed.mkdir(parents=True, exist_ok=True)

    for path in sorted(pending.glob("*.md")):
        run_one(path, vault)


def _quarantine(path: Path, failed_dir: Path, error: Exception) -> None:
    target = failed_dir / path.name
    path.rename(target)
    err = (
        f"# Executor error\n\n"
        f"```\n{type(error).__name__}: {error}\n```\n\n"
        f"## Traceback\n\n```\n{''.join(traceback.format_exception(error))}```\n"
    )
    target.with_name(target.stem + ".error.md").write_text(err, encoding="utf-8")


def main() -> int:
    config.RUN.mkdir(parents=True, exist_ok=True)
    lock_path = config.RUN / "execute.lock"
    with open(lock_path, "w") as fh:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("[execute] another run in progress, exiting", file=sys.stderr)
            return 0
        run_once(config.VAULT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
