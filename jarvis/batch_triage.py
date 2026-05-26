"""Batch triage agent — Phase 2, SP1. Orchestrates Sonnet-driven approval of Pending items."""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from jarvis.parser import load_proposal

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


_SEED_RULES = """\
- Reject `project` type with no body detail beyond a vague title
- Auto-approve `task` type with a concrete verb + object and confidence >= 0.80
- Always flag `event` type with review_required: true
"""


def pre_filter(items: list[PendingItem]) -> tuple[list[PendingItem], list[PendingItem]]:
    """Split items into (sonnet_pile, ask_pile) based on confidence threshold."""
    sonnet_pile: list[PendingItem] = []
    ask_pile: list[PendingItem] = []
    for item in items:
        if item.confidence >= CONFIDENCE_THRESHOLD:
            sonnet_pile.append(item)
        else:
            ask_pile.append(item)
    return sonnet_pile, ask_pile


def seed_triage_rules(rules_path: Path) -> None:
    """Write starter rules if triage-rules.md does not exist."""
    if not rules_path.exists():
        rules_path.write_text(_SEED_RULES, encoding="utf-8")


def read_memory(memory_dir: Path) -> tuple[str, str]:
    """Return (rules_text, history_tail_30_lines).

    Side effect: if approval-history.md exceeds 200 lines, it is trimmed in-place
    to the last 60 lines before reading.
    """
    rules_path = memory_dir / "triage-rules.md"
    history_path = memory_dir / "approval-history.md"
    rules_text = rules_path.read_text(encoding="utf-8") if rules_path.exists() else ""
    if not history_path.exists():
        return rules_text, ""
    all_lines = history_path.read_text(encoding="utf-8").splitlines(keepends=True)
    if len(all_lines) > 200:
        all_lines = all_lines[-60:]
        history_path.write_text("".join(all_lines), encoding="utf-8")
    history_tail = "".join(all_lines[-30:])
    return rules_text, history_tail
