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


from jarvis.batch_triage import enforce_event_policy, apply_edits_to_meta, apply_auto_decisions
from jarvis.parser import load_proposal


def test_enforce_event_policy_injects_review_required_for_approved_events() -> None:
    decisions = [
        Decision("event-party.md", "approve", "looks fine", {}),
        Decision("task-foo.md", "approve", "concrete verb", {}),
        Decision("event-concert.md", "reject", "too vague", {}),
    ]
    items_by_name = {
        "event-party.md": PendingItem(Path("event-party.md"), {"type": "event", "title": "party"}, ""),
        "task-foo.md":    PendingItem(Path("task-foo.md"),    {"type": "task",  "title": "foo"},   ""),
        "event-concert.md": PendingItem(Path("event-concert.md"), {"type": "event", "title": "concert"}, ""),
    }
    result = enforce_event_policy(decisions, items_by_name)
    event_approve = next(d for d in result if d.filename == "event-party.md")
    assert event_approve.edits.get("review_required") == "true"
    task_approve = next(d for d in result if d.filename == "task-foo.md")
    assert "review_required" not in task_approve.edits
    # rejected event is unchanged (no edits injected for rejected items)
    event_reject = next(d for d in result if d.filename == "event-concert.md")
    assert "review_required" not in event_reject.edits


def test_apply_edits_to_meta_updates_known_keys() -> None:
    meta = {"title": "old title", "type": "task", "priority": "low"}
    result = apply_edits_to_meta(meta.copy(), {"title": "new title", "priority": "high"})
    assert result["title"] == "new title"
    assert result["priority"] == "high"


def test_apply_edits_to_meta_skips_unknown_keys(capsys: pytest.CaptureFixture) -> None:
    meta = {"title": "foo", "type": "task"}
    result = apply_edits_to_meta(meta.copy(), {"title": "bar", "nonexistent_key": "x"})
    assert "nonexistent_key" not in result
    assert "nonexistent_key" in capsys.readouterr().err


def test_apply_edits_to_meta_coerces_confidence() -> None:
    meta = {"title": "foo", "type": "task", "confidence": 0.5}
    result = apply_edits_to_meta(meta.copy(), {"confidence": "0.9"})
    assert result["confidence"] == pytest.approx(0.9)


def test_apply_edits_to_meta_coerces_review_required() -> None:
    meta = {"title": "foo", "type": "event"}
    result = apply_edits_to_meta(meta.copy(), {"review_required": "true"})
    assert result["review_required"] is True


def test_apply_auto_decisions_approve_updates_status_and_edits(tmp_path: Path) -> None:
    pending = tmp_path / "Pending"
    rejected = tmp_path / "Rejected"
    pending.mkdir(); rejected.mkdir()
    _pending_item(pending, "task-foo.md", {"type": "task", "title": "foo", "status": "pending", "confidence": 0.9})
    item = load_pending_items(pending)[0]
    decision = Decision("task-foo.md", "approve", "concrete verb", {"priority": "high"})

    results = apply_auto_decisions([decision], {item.filename: item}, pending, rejected)

    updated_meta, _ = load_proposal(pending / "task-foo.md")
    assert updated_meta["status"] == "approved"
    assert updated_meta["priority"] == "high"
    assert len(results) == 1
    assert results[0].action == "auto-approved"
    assert results[0].source == "auto"


def test_apply_auto_decisions_reject_moves_file(tmp_path: Path) -> None:
    pending = tmp_path / "Pending"
    rejected = tmp_path / "Rejected"
    pending.mkdir(); rejected.mkdir()
    _pending_item(pending, "project-vague.md", {"type": "project", "title": "vague", "status": "pending", "confidence": 0.8})
    item = load_pending_items(pending)[0]
    decision = Decision("project-vague.md", "reject", "no scope", {})

    results = apply_auto_decisions([decision], {item.filename: item}, pending, rejected)

    assert not (pending / "project-vague.md").exists()
    assert (rejected / "project-vague.md").exists()
    rejected_meta, _ = load_proposal(rejected / "project-vague.md")
    assert rejected_meta["status"] == "rejected"
    assert results[0].action == "auto-rejected"


def test_apply_auto_decisions_skips_unknown_filename(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    pending = tmp_path / "Pending"
    rejected = tmp_path / "Rejected"
    pending.mkdir(); rejected.mkdir()
    decision = Decision("ghost.md", "approve", "sure", {})
    results = apply_auto_decisions([decision], {}, pending, rejected)
    assert results == []
    assert "ghost.md" in capsys.readouterr().err


from jarvis.batch_triage import interactive_loop


def test_interactive_loop_approve(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pending = tmp_path / "Pending"
    rejected = tmp_path / "Rejected"
    pending.mkdir(); rejected.mkdir()
    _pending_item(pending, "task-foo.md", {"type": "task", "title": "foo", "status": "pending", "confidence": 0.45})
    item = load_pending_items(pending)[0]

    monkeypatch.setattr("jarvis.batch_triage._read_key", lambda: "a")
    results = interactive_loop([item], {"task-foo.md": "unclear"}, pending, rejected)

    assert len(results) == 1
    assert results[0].action == "ask→approved"
    updated_meta, _ = load_proposal(pending / "task-foo.md")
    assert updated_meta["status"] == "approved"


def test_interactive_loop_reject(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pending = tmp_path / "Pending"
    rejected = tmp_path / "Rejected"
    pending.mkdir(); rejected.mkdir()
    _pending_item(pending, "task-bar.md", {"type": "task", "title": "bar", "status": "pending", "confidence": 0.4})
    item = load_pending_items(pending)[0]

    monkeypatch.setattr("jarvis.batch_triage._read_key", lambda: "r")
    results = interactive_loop([item], {}, pending, rejected)

    assert results[0].action == "ask→rejected"
    assert not (pending / "task-bar.md").exists()
    assert (rejected / "task-bar.md").exists()


def test_interactive_loop_skip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pending = tmp_path / "Pending"
    rejected = tmp_path / "Rejected"
    pending.mkdir(); rejected.mkdir()
    _pending_item(pending, "task-baz.md", {"type": "task", "title": "baz", "status": "pending", "confidence": 0.3})
    item = load_pending_items(pending)[0]

    monkeypatch.setattr("jarvis.batch_triage._read_key", lambda: "s")
    results = interactive_loop([item], {}, pending, rejected)

    assert results[0].action == "ask→skipped"
    meta, _ = load_proposal(pending / "task-baz.md")
    assert meta["status"] == "pending"  # untouched


def test_interactive_loop_edit_then_approve(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pending = tmp_path / "Pending"
    rejected = tmp_path / "Rejected"
    pending.mkdir(); rejected.mkdir()
    _pending_item(pending, "task-foo.md", {"type": "task", "title": "old", "status": "pending", "confidence": 0.4})
    item = load_pending_items(pending)[0]

    keys = iter(["e", "a"])
    monkeypatch.setattr("jarvis.batch_triage._read_key", lambda: next(keys))
    inputs_iter = iter(["title", "new title"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs_iter))

    results = interactive_loop([item], {}, pending, rejected)

    assert results[0].action == "ask→edited+approved"
    updated, _ = load_proposal(pending / "task-foo.md")
    assert updated["title"] == "new title"
    assert updated["status"] == "approved"


def test_interactive_loop_expand_then_approve(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pending = tmp_path / "Pending"
    rejected = tmp_path / "Rejected"
    pending.mkdir(); rejected.mkdir()
    _pending_item(pending, "task-foo.md", {"type": "task", "title": "foo", "status": "pending", "confidence": 0.4})
    item = load_pending_items(pending)[0]

    keys = iter(["?", "a"])
    monkeypatch.setattr("jarvis.batch_triage._read_key", lambda: next(keys))
    results = interactive_loop([item], {}, pending, rejected)
    assert results[0].action == "ask→approved"


from jarvis.batch_triage import AppliedDecision, append_history, write_batch_log


def test_append_history_creates_file_with_correct_format(tmp_path: Path) -> None:
    history_path = tmp_path / "approval-history.md"
    entries = [
        AppliedDecision("task-foo.md", "auto-approved", "auto", "-"),
        AppliedDecision("task-bar.md", "ask→rejected", "ask", "no action verb"),
    ]
    append_history(history_path, entries)
    text = history_path.read_text()
    assert "task-foo" in text
    assert "auto-approved" in text
    assert "task-bar" in text
    assert "ask→rejected" in text
    assert '"no action verb"' in text


def test_append_history_appends_not_overwrites(tmp_path: Path) -> None:
    history_path = tmp_path / "approval-history.md"
    history_path.write_text("- 2026-05-25 | old-item | auto-approved | -\n")
    entries = [AppliedDecision("new-item.md", "auto-approved", "auto", "-")]
    append_history(history_path, entries)
    text = history_path.read_text()
    assert "old-item" in text
    assert "new-item" in text


def test_append_history_uses_dash_for_empty_reason(tmp_path: Path) -> None:
    history_path = tmp_path / "approval-history.md"
    entries = [AppliedDecision("task-foo.md", "auto-approved", "auto", "")]
    append_history(history_path, entries)
    text = history_path.read_text()
    assert " | - " in text or text.endswith("| -\n")


def test_write_batch_log_creates_markdown_table(tmp_path: Path) -> None:
    log_path = tmp_path / "2026-05-26-batch.md"
    decisions = [
        AppliedDecision("task-a.md", "auto-approved", "auto", "-"),
        AppliedDecision("task-b.md", "ask→rejected", "ask", "vague"),
    ]
    write_batch_log(log_path, decisions)
    text = log_path.read_text()
    assert "task-a.md" in text
    assert "auto-approved" in text
    assert "task-b.md" in text
    assert "ask→rejected" in text
    assert "# Batch Triage" in text


def test_append_history_uses_dash_for_reason_dash(tmp_path: Path) -> None:
    history_path = tmp_path / "approval-history.md"
    entries = [AppliedDecision("task-foo.md", "auto-approved", "auto", "-")]
    append_history(history_path, entries)
    text = history_path.read_text()
    # When reason IS "-", it should render as bare "-" not as '"-"'
    assert '"-"' not in text
    assert "| -" in text


# ---------------------------------------------------------------------------
# Task 9 — main()
# ---------------------------------------------------------------------------
from jarvis.batch_triage import main as batch_main


def test_main_exits_0_when_nothing_to_triage(fake_vault: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    # fake_vault has an empty Pending directory
    import importlib
    import jarvis.config as cfg
    importlib.reload(cfg)
    # Ensure Memory and Logs dirs exist
    (fake_vault / "_Jarvis/Memory").mkdir(parents=True, exist_ok=True)
    (fake_vault / "_Jarvis/Logs").mkdir(parents=True, exist_ok=True)
    result = batch_main()
    assert result == 0
    assert "Nothing to triage" in capsys.readouterr().out


def test_main_calls_sonnet_for_high_confidence_items(fake_vault: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import importlib
    import jarvis.config as cfg
    importlib.reload(cfg)
    (fake_vault / "_Jarvis/Memory").mkdir(parents=True, exist_ok=True)
    (fake_vault / "_Jarvis/Logs").mkdir(parents=True, exist_ok=True)
    dump_proposal(
        cfg.PENDING / "task-buy-milk.md",
        {"type": "task", "title": "Buy milk", "status": "pending", "confidence": 0.92},
        "## Original capture\n> buy milk",
    )

    mock_block = MagicMock()
    mock_block.type = "tool_use"
    mock_block.name = "submit_decisions"
    mock_block.input = {"decisions": [{"filename": "task-buy-milk.md", "action": "approve", "reason": "concrete verb", "edits": {}}]}
    mock_response = MagicMock()
    mock_response.content = [mock_block]
    mock_client = MagicMock()
    mock_client.messages.create.return_value = mock_response

    monkeypatch.setattr("jarvis.batch_triage.anthropic.Anthropic", lambda **_: mock_client)
    result = batch_main()

    assert result == 0
    mock_client.messages.create.assert_called_once()
    updated, _ = load_proposal(cfg.PENDING / "task-buy-milk.md")
    assert updated["status"] == "approved"


def test_main_returns_1_on_sonnet_failure(fake_vault: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import importlib
    import jarvis.config as cfg
    importlib.reload(cfg)
    (fake_vault / "_Jarvis/Memory").mkdir(parents=True, exist_ok=True)
    (fake_vault / "_Jarvis/Logs").mkdir(parents=True, exist_ok=True)
    dump_proposal(
        cfg.PENDING / "task-foo.md",
        {"type": "task", "title": "foo", "status": "pending", "confidence": 0.85},
        "body",
    )
    mock_client = MagicMock()
    mock_client.messages.create.side_effect = RuntimeError("API error")
    monkeypatch.setattr("jarvis.batch_triage.anthropic.Anthropic", lambda **_: mock_client)

    result = batch_main()
    assert result == 1
    # Pending item must remain untouched
    meta, _ = load_proposal(cfg.PENDING / "task-foo.md")
    assert meta["status"] == "pending"
