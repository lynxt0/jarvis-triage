"""Reads vault paths from environment variables set by etc/config.sh."""
from __future__ import annotations

import os
from pathlib import Path


def _env_path(name: str, default: Path) -> Path:
    raw = os.environ.get(name)
    return Path(raw) if raw else default


_HOME = Path.home()
VAULT: Path = _env_path("JARVIS_VAULT", _HOME / "Desktop/vault-ready/My Second Brain")
ROOT: Path = _env_path("JARVIS_ROOT", _HOME / "jarvis")

INBOX: Path = VAULT / "00_Inbox/captures"
PROCESSED: Path = INBOX / "_processed"
PROPOSALS: Path = VAULT / "_Jarvis/Proposed"
PENDING: Path = PROPOSALS / "Pending"
DONE: Path = PROPOSALS / "Done"
FAILED: Path = PROPOSALS / "Failed"
REJECTED: Path = PROPOSALS / "Rejected"

LOGS: Path = ROOT / "logs"
RUN: Path = ROOT / "run"

CAPTURE_PORT: int = int(os.environ.get("JARVIS_CAPTURE_PORT") or "5577")
HAIKU_MODEL: str = os.environ.get("JARVIS_HAIKU_MODEL") or "claude-haiku-4-5-20251001"
