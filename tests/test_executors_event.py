from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from jarvis.executors import event


def _ok_result() -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")


def test_execute_builds_correct_gcalcli_command(fake_vault: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mock = MagicMock(return_value=_ok_result())
    monkeypatch.setattr(event.subprocess, "run", mock)
    event.execute(
        {
            "title": "Dentist",
            "when": "2026-05-25T15:00:00+10:00",
            "duration_min": 45,
            "location": "Sydney Dental",
        },
        fake_vault,
    )
    args = mock.call_args.args[0]
    assert args[0] == "gcalcli"
    assert "add" in args
    assert "--title" in args and "Dentist" in args
    assert "--when" in args and "2026-05-25T15:00:00+10:00" in args
    assert "--duration" in args and "45" in args
    assert "--where" in args and "Sydney Dental" in args


def test_execute_defaults_duration_to_30(fake_vault: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mock = MagicMock(return_value=_ok_result())
    monkeypatch.setattr(event.subprocess, "run", mock)
    event.execute({"title": "Coffee", "when": "2026-05-26T10:00:00+10:00"}, fake_vault)
    args = mock.call_args.args[0]
    assert "30" in args


def test_execute_omits_where_when_no_location(fake_vault: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mock = MagicMock(return_value=_ok_result())
    monkeypatch.setattr(event.subprocess, "run", mock)
    event.execute({"title": "Coffee", "when": "2026-05-26T10:00:00+10:00"}, fake_vault)
    args = mock.call_args.args[0]
    assert "--where" not in args


def test_execute_raises_on_nonzero_exit(fake_vault: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mock = MagicMock(return_value=subprocess.CompletedProcess(args=[], returncode=2, stdout="", stderr="auth error"))
    monkeypatch.setattr(event.subprocess, "run", mock)
    with pytest.raises(RuntimeError, match="gcalcli"):
        event.execute({"title": "Coffee", "when": "2026-05-26T10:00:00+10:00"}, fake_vault)


def test_execute_raises_when_when_field_missing(fake_vault: Path) -> None:
    with pytest.raises(KeyError):
        event.execute({"title": "Coffee"}, fake_vault)
