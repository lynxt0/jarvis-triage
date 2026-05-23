"""Shared pytest fixtures."""
from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest


@pytest.fixture()
def fake_vault(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[Path, None, None]:
    """Build a vault skeleton at tmp_path and point jarvis.config at it.

    Reloads jarvis.config on both setup and teardown so module-level paths
    don't leak between tests.
    """
    vault = tmp_path / "vault"
    for sub in [
        "00_Inbox/captures/_processed",
        "_Jarvis/Proposed/Pending",
        "_Jarvis/Proposed/Done",
        "_Jarvis/Proposed/Failed",
        "_Jarvis/Proposed/Rejected",
        "10_Projects/_Unsorted",
        "20_Areas",
        "30_Resources",
    ]:
        (vault / sub).mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("JARVIS_VAULT", str(vault))
    monkeypatch.setenv("JARVIS_ROOT", str(tmp_path / "jarvis_root"))
    (tmp_path / "jarvis_root" / "run").mkdir(parents=True, exist_ok=True)

    import importlib

    import jarvis.config as cfg

    importlib.reload(cfg)
    try:
        yield vault
    finally:
        # monkeypatch restores env vars; reload so config matches them again
        importlib.reload(cfg)
