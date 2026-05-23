from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from jarvis.execute import run_once
from jarvis.parser import dump_proposal


def _write(pending: Path, name: str, meta: dict, body: str = "## Original capture\n> x\n") -> Path:
    p = pending / name
    dump_proposal(p, meta, body)
    return p


def test_run_once_dispatches_approved_shopping_and_moves_to_done(fake_vault: Path) -> None:
    pending = fake_vault / "_Jarvis/Proposed/Pending"
    done = fake_vault / "_Jarvis/Proposed/Done"
    p = _write(pending, "p1.md", {"type": "shopping", "title": "milk", "status": "approved"})
    run_once(fake_vault)
    assert not p.exists()
    assert (done / "p1.md").exists()
    assert "- [ ] milk" in (fake_vault / "20_Areas/Shopping.md").read_text()


def test_run_once_skips_pending_status(fake_vault: Path) -> None:
    pending = fake_vault / "_Jarvis/Proposed/Pending"
    p = _write(pending, "p2.md", {"type": "shopping", "title": "milk", "status": "pending"})
    run_once(fake_vault)
    assert p.exists()
    shopping = fake_vault / "20_Areas/Shopping.md"
    assert not shopping.exists() or "milk" not in shopping.read_text()


def test_run_once_quarantines_unknown_type(fake_vault: Path) -> None:
    pending = fake_vault / "_Jarvis/Proposed/Pending"
    failed = fake_vault / "_Jarvis/Proposed/Failed"
    p = _write(pending, "p3.md", {"type": "weirdtype", "title": "x", "status": "approved"})
    run_once(fake_vault)
    assert not p.exists()
    assert (failed / "p3.md").exists()
    assert (failed / "p3.error.md").exists()


def test_run_once_quarantines_on_executor_exception(fake_vault: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from jarvis.executors import event

    mock = MagicMock(side_effect=RuntimeError("gcalcli boom"))
    monkeypatch.setattr(event, "execute", mock)

    pending = fake_vault / "_Jarvis/Proposed/Pending"
    failed = fake_vault / "_Jarvis/Proposed/Failed"
    p = _write(
        pending,
        "p4.md",
        {"type": "event", "title": "Dentist", "when": "2026-05-25T15:00:00+10:00", "status": "approved"},
    )
    run_once(fake_vault)
    assert not p.exists()
    assert (failed / "p4.md").exists()
    err = (failed / "p4.error.md").read_text()
    assert "gcalcli boom" in err


def test_run_once_processes_in_filename_sorted_order(fake_vault: Path) -> None:
    pending = fake_vault / "_Jarvis/Proposed/Pending"
    _write(pending, "2026-05-23-1432-shopping-b.md", {"type": "shopping", "title": "b", "status": "approved"})
    _write(pending, "2026-05-23-1430-shopping-a.md", {"type": "shopping", "title": "a", "status": "approved"})
    run_once(fake_vault)
    contents = (fake_vault / "20_Areas/Shopping.md").read_text()
    assert contents.index("- [ ] a") < contents.index("- [ ] b")
