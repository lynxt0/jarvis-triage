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

CAPTURE_PORT: int = int(os.environ.get("JARVIS_CAPTURE_PORT") or "5578")
HAIKU_MODEL: str = os.environ.get("JARVIS_HAIKU_MODEL") or "claude-haiku-4-5-20251001"
SONNET_MODEL: str = os.environ.get("JARVIS_SONNET_MODEL") or "claude-sonnet-4-5-20251001"
OPUS_MODEL: str = os.environ.get("JARVIS_OPUS_MODEL") or "claude-opus-4-5-20251001"
MEMORY: Path = _env_path("JARVIS_MEMORY", VAULT / "_Jarvis/Memory")
VAULT_LOGS: Path = VAULT / "_Jarvis/Logs"
APPROVAL_HISTORY: Path = MEMORY / "approval-history.md"
TRIAGE_RULES: Path = MEMORY / "triage-rules.md"
def _default_batch_triage_skill() -> Path:
    in_repo = ROOT / "skills/jarvis-batch-triage/SKILL.md"
    if in_repo.exists():
        return in_repo
    return _HOME / ".claude/skills/jarvis-batch-triage/SKILL.md"


BATCH_TRIAGE_SKILL_FILE: Path = _env_path(
    "JARVIS_BATCH_TRIAGE_SKILL",
    _default_batch_triage_skill(),
)
