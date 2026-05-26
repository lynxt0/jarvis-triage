from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.batch_triage import PendingItem, load_pending_items
from jarvis.parser import dump_proposal


def _pending_item(directory: Path, name: str, meta: dict, body: str = "## Body\n") -> Path:
    p = directory / name
    dump_proposal(p, meta, body)
    return p


def test_load_pending_items_returns_all_md_files(tmp_path: Path) -> None:
    pending = tmp_path / "Pending"
    pending.mkdir()
    _pending_item(pending, "task-foo.md", {"type": "task", "title": "foo", "status": "pending", "confidence": 0.85})
    _pending_item(pending, "event-bar.md", {"type": "event", "title": "bar", "status": "pending", "confidence": 0.72})
    items = load_pending_items(pending)
    assert len(items) == 2
    assert {i.filename for i in items} == {"task-foo.md", "event-bar.md"}


def test_load_pending_items_parses_metadata(tmp_path: Path) -> None:
    pending = tmp_path / "Pending"
    pending.mkdir()
    _pending_item(pending, "task-foo.md", {"type": "task", "title": "Do the thing", "status": "pending", "confidence": 0.91})
    items = load_pending_items(pending)
    assert items[0].meta["title"] == "Do the thing"
    assert items[0].confidence == pytest.approx(0.91)
    assert items[0].item_type == "task"


def test_load_pending_items_skips_bad_frontmatter(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    pending = tmp_path / "Pending"
    pending.mkdir()
    (pending / "bad.md").write_text("no frontmatter here\n")
    items = load_pending_items(pending)
    assert items == []
    captured = capsys.readouterr()
    assert "bad.md" in captured.err


def test_load_pending_items_empty_dir(tmp_path: Path) -> None:
    pending = tmp_path / "Pending"
    pending.mkdir()
    assert load_pending_items(pending) == []


def test_load_pending_items_sorted_by_filename(tmp_path: Path) -> None:
    pending = tmp_path / "Pending"
    pending.mkdir()
    _pending_item(pending, "2026-05-26-task-b.md", {"type": "task", "title": "b", "status": "pending", "confidence": 0.8})
    _pending_item(pending, "2026-05-25-task-a.md", {"type": "task", "title": "a", "status": "pending", "confidence": 0.9})
    items = load_pending_items(pending)
    assert items[0].filename == "2026-05-25-task-a.md"
    assert items[1].filename == "2026-05-26-task-b.md"
