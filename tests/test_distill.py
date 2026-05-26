from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest


def test_run_distillation_overwrites_rules_with_opus_output(tmp_path: Path) -> None:
    from jarvis.distill import run_distillation

    history_path = tmp_path / "approval-history.md"
    history_path.write_text(
        "- 2026-05-26 | task-a | auto-approved | -\n"
        "- 2026-05-26 | project-b | auto-rejected | vague title\n"
    )
    rules_path = tmp_path / "triage-rules.md"
    rules_path.write_text("old rules\n")

    mock_block = MagicMock()
    mock_block.type = "text"
    mock_block.text = "- Rule 1\n- Rule 2\n- Rule 3\n"
    mock_response = MagicMock()
    mock_response.content = [mock_block]
    mock_client = MagicMock()
    mock_client.messages.create.return_value = mock_response

    count = run_distillation(history_path, rules_path, mock_client)

    assert count == 3
    assert rules_path.read_text() == "- Rule 1\n- Rule 2\n- Rule 3\n"


def test_run_distillation_keeps_existing_rules_on_empty_response(tmp_path: Path) -> None:
    from jarvis.distill import run_distillation

    history_path = tmp_path / "approval-history.md"
    history_path.write_text("- 2026-05-26 | task-a | auto-approved | -\n")
    rules_path = tmp_path / "triage-rules.md"
    rules_path.write_text("existing rules\n")

    mock_block = MagicMock()
    mock_block.type = "text"
    mock_block.text = "   "  # whitespace only
    mock_response = MagicMock()
    mock_response.content = [mock_block]
    mock_client = MagicMock()
    mock_client.messages.create.return_value = mock_response

    count = run_distillation(history_path, rules_path, mock_client)

    assert count == 0
    assert rules_path.read_text() == "existing rules\n"  # unchanged


def test_run_distillation_passes_full_history_to_opus(tmp_path: Path) -> None:
    from jarvis.distill import run_distillation

    history_path = tmp_path / "approval-history.md"
    lines = [f"- 2026-05-26 | item-{i} | auto-approved | -\n" for i in range(100)]
    history_path.write_text("".join(lines))
    rules_path = tmp_path / "triage-rules.md"

    mock_block = MagicMock()
    mock_block.type = "text"
    mock_block.text = "- Rule 1\n"
    mock_response = MagicMock()
    mock_response.content = [mock_block]
    mock_client = MagicMock()
    mock_client.messages.create.return_value = mock_response

    run_distillation(history_path, rules_path, mock_client)

    call_args = mock_client.messages.create.call_args
    messages = call_args.kwargs["messages"]
    # All 100 items must appear in the user message
    assert "item-0" in str(messages)
    assert "item-99" in str(messages)


def test_run_distillation_missing_history_exits_with_warning(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    from jarvis.distill import run_distillation

    history_path = tmp_path / "approval-history.md"  # does not exist
    rules_path = tmp_path / "triage-rules.md"
    mock_client = MagicMock()

    count = run_distillation(history_path, rules_path, mock_client)
    assert count == 0
    mock_client.messages.create.assert_not_called()
    captured = capsys.readouterr()
    assert "no history" in captured.out.lower() or "no history" in captured.err.lower()
