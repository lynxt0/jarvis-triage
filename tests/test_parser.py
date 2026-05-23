from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.parser import dump_proposal, load_proposal


def test_load_proposal_returns_metadata_and_body(tmp_path: Path) -> None:
    path = tmp_path / "p.md"
    path.write_text(
        "---\n"
        "type: shopping\n"
        "title: oat milk\n"
        "status: approved\n"
        "confidence: 0.9\n"
        "---\n"
        "body text\n"
    )
    meta, body = load_proposal(path)
    assert meta["type"] == "shopping"
    assert meta["title"] == "oat milk"
    assert meta["status"] == "approved"
    assert meta["confidence"] == 0.9
    assert "body text" in body


def test_load_proposal_missing_frontmatter_raises(tmp_path: Path) -> None:
    path = tmp_path / "p.md"
    path.write_text("no frontmatter here\n")
    with pytest.raises(ValueError, match="frontmatter"):
        load_proposal(path)


def test_dump_proposal_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "p.md"
    dump_proposal(path, {"type": "task", "title": "fix bike", "status": "pending"}, "## Original capture\n> fix bike\n")
    meta, body = load_proposal(path)
    assert meta["type"] == "task"
    assert meta["title"] == "fix bike"
    assert "fix bike" in body


def test_load_proposal_empty_frontmatter_raises(tmp_path: Path) -> None:
    path = tmp_path / "p.md"
    path.write_text("---\n---\nbody only\n")
    with pytest.raises(ValueError, match="empty"):
        load_proposal(path)


def test_load_proposal_invalid_yaml_raises_valueerror(tmp_path: Path) -> None:
    path = tmp_path / "p.md"
    path.write_text("---\ntype: [unclosed\n---\nbody\n")
    with pytest.raises(ValueError, match="invalid YAML"):
        load_proposal(path)
