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


from jarvis.batch_triage import pre_filter, read_memory, seed_triage_rules


def test_pre_filter_splits_on_threshold(tmp_path: Path) -> None:
    items = [
        PendingItem(Path("a.md"), {"confidence": 0.75, "type": "task", "title": "foo"}, ""),
        PendingItem(Path("b.md"), {"confidence": 0.45, "type": "task", "title": "bar"}, ""),
        PendingItem(Path("c.md"), {"confidence": 0.60, "type": "task", "title": "baz"}, ""),
    ]
    sonnet_pile, ask_pile = pre_filter(items)
    assert len(sonnet_pile) == 2  # 0.75 and 0.60 both pass (>= threshold)
    assert len(ask_pile) == 1    # 0.45 fails
    assert ask_pile[0].filename == "b.md"


def test_pre_filter_all_high_confidence(tmp_path: Path) -> None:
    items = [PendingItem(Path("a.md"), {"confidence": 0.9, "type": "task", "title": "x"}, "")]
    sonnet_pile, ask_pile = pre_filter(items)
    assert len(sonnet_pile) == 1
    assert ask_pile == []


def test_pre_filter_all_low_confidence(tmp_path: Path) -> None:
    items = [PendingItem(Path("a.md"), {"confidence": 0.1, "type": "task", "title": "x"}, "")]
    sonnet_pile, ask_pile = pre_filter(items)
    assert sonnet_pile == []
    assert len(ask_pile) == 1


def test_seed_triage_rules_creates_file_when_absent(tmp_path: Path) -> None:
    rules_path = tmp_path / "triage-rules.md"
    seed_triage_rules(rules_path)
    assert rules_path.exists()
    text = rules_path.read_text()
    assert "Reject" in text
    assert "event" in text.lower()


def test_seed_triage_rules_does_not_overwrite_existing(tmp_path: Path) -> None:
    rules_path = tmp_path / "triage-rules.md"
    rules_path.write_text("- existing rule\n")
    seed_triage_rules(rules_path)
    assert rules_path.read_text() == "- existing rule\n"


def test_read_memory_missing_files_returns_empty_strings(tmp_path: Path) -> None:
    rules, history = read_memory(tmp_path)
    assert rules == ""
    assert history == ""


def test_read_memory_returns_rules_and_last_30_history_lines(tmp_path: Path) -> None:
    rules_path = tmp_path / "triage-rules.md"
    rules_path.write_text("- Rule 1\n- Rule 2\n")
    history_path = tmp_path / "approval-history.md"
    lines = [f"- 2026-05-26 | item-{i} | auto-approved | -\n" for i in range(50)]
    history_path.write_text("".join(lines))
    rules, history = read_memory(tmp_path)
    assert rules == "- Rule 1\n- Rule 2\n"
    returned_lines = [ln for ln in history.splitlines() if ln.strip()]
    assert len(returned_lines) == 30
    assert "item-49" in history  # most recent preserved
    assert "item-0" not in history  # earliest not in tail-30


def test_read_memory_trims_file_over_200_lines(tmp_path: Path) -> None:
    history_path = tmp_path / "approval-history.md"
    lines = [f"- 2026-05-26 | item-{i} | auto-approved | -\n" for i in range(210)]
    history_path.write_text("".join(lines))
    (tmp_path / "triage-rules.md").write_text("")
    read_memory(tmp_path)
    remaining = history_path.read_text().splitlines()
    assert len(remaining) == 60
    assert "item-209" in history_path.read_text()
    assert "item-0" not in history_path.read_text()


from unittest.mock import MagicMock
from jarvis.batch_triage import build_user_message, call_sonnet, Decision


def test_build_user_message_includes_all_items(tmp_path: Path) -> None:
    items = [
        PendingItem(Path("task-foo.md"), {"type": "task", "title": "Fix the thing", "confidence": 0.9}, "body of foo"),
        PendingItem(Path("event-bar.md"), {"type": "event", "title": "Team standup", "confidence": 0.7}, "body of bar"),
    ]
    msg = build_user_message(items, "- Rule 1\n", "- history line\n")
    assert "task-foo.md" in msg
    assert "event-bar.md" in msg
    assert "Rule 1" in msg
    assert "history line" in msg
    assert "body of foo" in msg
    assert "body of bar" in msg


def test_build_user_message_handles_empty_memory(tmp_path: Path) -> None:
    items = [PendingItem(Path("task-foo.md"), {"type": "task", "title": "x", "confidence": 0.8}, "body")]
    msg = build_user_message(items, "", "")
    assert "task-foo.md" in msg  # items still present
    assert "(none)" in msg  # empty memory placeholders


def test_call_sonnet_returns_decisions(tmp_path: Path) -> None:
    items = [
        PendingItem(
            Path("task-foo.md"),
            {"type": "task", "title": "Buy groceries", "status": "pending", "confidence": 0.9},
            "body",
        )
    ]
    mock_block = MagicMock()
    mock_block.type = "tool_use"
    mock_block.name = "submit_decisions"
    mock_block.input = {
        "decisions": [
            {"filename": "task-foo.md", "action": "approve", "reason": "concrete verb + object", "edits": {}}
        ]
    }
    mock_response = MagicMock()
    mock_response.content = [mock_block]
    mock_client = MagicMock()
    mock_client.messages.create.return_value = mock_response

    decisions = call_sonnet(items, "system prompt", "- Rule 1\n", "- history\n", mock_client)

    assert len(decisions) == 1
    assert decisions[0].filename == "task-foo.md"
    assert decisions[0].action == "approve"
    assert decisions[0].reason == "concrete verb + object"
    assert decisions[0].edits == {}
    mock_client.messages.create.assert_called_once()


def test_call_sonnet_raises_on_no_tool_use_block(tmp_path: Path) -> None:
    items = [PendingItem(Path("task-foo.md"), {"type": "task", "title": "x", "confidence": 0.9}, "")]
    mock_response = MagicMock()
    mock_response.content = [MagicMock(type="text", text="sorry")]
    mock_client = MagicMock()
    mock_client.messages.create.return_value = mock_response

    with pytest.raises(RuntimeError, match="no tool_use block"):
        call_sonnet(items, "sys", "", "", mock_client)
