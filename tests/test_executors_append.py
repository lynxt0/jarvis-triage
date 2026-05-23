from __future__ import annotations

from pathlib import Path

from jarvis.executors.append import (
    execute_question,
    execute_resource,
    execute_shopping,
    execute_task,
)


def test_execute_shopping_appends_line(fake_vault: Path) -> None:
    execute_shopping({"title": "oat milk", "quantity": 2}, fake_vault)
    contents = (fake_vault / "20_Areas/Shopping.md").read_text()
    assert "- [ ] oat milk (×2)" in contents


def test_execute_shopping_defaults_quantity_to_1(fake_vault: Path) -> None:
    execute_shopping({"title": "bread"}, fake_vault)
    contents = (fake_vault / "20_Areas/Shopping.md").read_text()
    assert "- [ ] bread (×1)" in contents


def test_execute_question_appends_line(fake_vault: Path) -> None:
    execute_question({"title": "what does xargs -I do?"}, fake_vault)
    contents = (fake_vault / "30_Resources/Questions.md").read_text()
    assert "- [ ] what does xargs -I do?" in contents


def test_execute_resource_with_url_writes_markdown_link(fake_vault: Path) -> None:
    execute_resource({"title": "Karpathy wiki", "url": "https://example.com/k"}, fake_vault)
    contents = (fake_vault / "30_Resources/Inbox.md").read_text()
    assert "- [Karpathy wiki](https://example.com/k)" in contents


def test_execute_resource_without_url_writes_title_only(fake_vault: Path) -> None:
    execute_resource({"title": "read SICP"}, fake_vault)
    contents = (fake_vault / "30_Resources/Inbox.md").read_text()
    assert "- read SICP" in contents


def test_execute_task_with_project_writes_to_project_tasks(fake_vault: Path) -> None:
    execute_task({"title": "fix bike", "project": "Bike Repair"}, fake_vault)
    target = fake_vault / "10_Projects/Bike Repair/tasks.md"
    assert target.exists()
    assert "- [ ] fix bike" in target.read_text()


def test_execute_task_without_project_writes_to_unsorted(fake_vault: Path) -> None:
    execute_task({"title": "buy stamps"}, fake_vault)
    target = fake_vault / "10_Projects/_Unsorted/tasks.md"
    assert target.exists()
    assert "- [ ] buy stamps" in target.read_text()


def test_execute_task_high_priority_marks_line(fake_vault: Path) -> None:
    execute_task({"title": "renew passport", "priority": "high"}, fake_vault)
    target = fake_vault / "10_Projects/_Unsorted/tasks.md"
    assert "- [ ] (high) renew passport" in target.read_text()
