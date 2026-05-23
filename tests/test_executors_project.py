from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.executors.project import execute


def test_execute_creates_project_folder_and_scaffolds(fake_vault: Path) -> None:
    execute({"title": "Learn Rust"}, fake_vault)
    project = fake_vault / "10_Projects/Learn Rust"
    assert project.is_dir()
    assert (project / "index.md").exists()
    assert (project / "tasks.md").exists()
    assert (project / "notes.md").exists()


def test_execute_index_has_frontmatter_and_title(fake_vault: Path) -> None:
    execute({"title": "Learn Rust"}, fake_vault)
    index = (fake_vault / "10_Projects/Learn Rust/index.md").read_text()
    assert index.startswith("---")
    assert "type: project" in index
    assert "Learn Rust" in index


def test_execute_skips_if_project_exists(fake_vault: Path) -> None:
    target = fake_vault / "10_Projects/Existing"
    target.mkdir(parents=True)
    (target / "index.md").write_text("pre-existing\n")
    execute({"title": "Existing"}, fake_vault)
    assert (target / "index.md").read_text() == "pre-existing\n"


def test_execute_rejects_path_traversal(fake_vault: Path) -> None:
    with pytest.raises(ValueError, match="invalid"):
        execute({"title": "../escape"}, fake_vault)


def test_execute_rejects_single_dot(fake_vault: Path) -> None:
    with pytest.raises(ValueError, match="invalid"):
        execute({"title": "."}, fake_vault)


def test_execute_rejects_null_byte(fake_vault: Path) -> None:
    with pytest.raises(ValueError, match="invalid"):
        execute({"title": "ok\x00name"}, fake_vault)
