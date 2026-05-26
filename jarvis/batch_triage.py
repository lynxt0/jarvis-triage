"""Batch triage agent — Phase 2, SP1. Orchestrates Sonnet-driven approval of Pending items."""
from __future__ import annotations

import sys
import tty
import termios
import shutil
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from jarvis import config
from jarvis.parser import dump_proposal, load_proposal

# Frontmatter keys that Sonnet is permitted to suggest edits for.
VALID_EDIT_KEYS = frozenset(
    {"title", "type", "priority", "project", "when", "tags", "confidence", "review_required"}
)

# Items with confidence below this threshold skip the Sonnet call and go straight to the ask pile.
CONFIDENCE_THRESHOLD = 0.60


@dataclass
class PendingItem:
    path: Path
    meta: dict[str, Any]
    body: str

    @property
    def filename(self) -> str:
        return self.path.name

    @property
    def confidence(self) -> float:
        return float(self.meta.get("confidence", 0.0))

    @property
    def item_type(self) -> str:
        return str(self.meta.get("type", "unknown"))


@dataclass
class Decision:
    """A triage decision returned by Sonnet."""
    filename: str
    action: str  # "approve" | "reject" | "ask"
    reason: str
    edits: dict[str, str] = field(default_factory=dict)


@dataclass
class AppliedDecision:
    """A decision that has been applied to disk, ready to be logged."""
    filename: str
    action: str   # e.g. "auto-approved", "auto-rejected", "ask→approved", "ask→skipped", ...
    source: str   # "auto" | "ask"
    reason: str


def load_pending_items(pending_dir: Path) -> list[PendingItem]:
    """Read all .md files from pending_dir, parse frontmatter, skip malformed ones."""
    items: list[PendingItem] = []
    for path in sorted(pending_dir.glob("*.md")):
        try:
            meta, body = load_proposal(path)
        except Exception as exc:
            print(f"[batch-triage] WARN: skipping {path.name} — {exc}", file=sys.stderr)
            continue
        items.append(PendingItem(path=path, meta=meta, body=body))
    return items
