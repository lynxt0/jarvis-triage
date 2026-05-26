"""Batch triage agent — Phase 2, SP1. Orchestrates Sonnet-driven approval of Pending items."""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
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


_SUBMIT_DECISIONS_TOOL = {
    "name": "submit_decisions",
    "description": "Submit triage decisions for all pending items.",
    "input_schema": {
        "type": "object",
        "properties": {
            "decisions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "filename": {"type": "string"},
                        "action":   {"type": "string", "enum": ["approve", "reject", "ask"]},
                        "reason":   {"type": "string"},
                        "edits": {
                            "type": "object",
                            "additionalProperties": {"type": "string"},
                        },
                    },
                    "required": ["filename", "action", "reason"],
                },
            }
        },
        "required": ["decisions"],
    },
}


def build_user_message(items: list[PendingItem], rules_text: str, history_tail: str) -> str:
    """Format items + memory into a Sonnet user message."""
    parts: list[str] = [
        "## Triage Rules\n\n",
        rules_text.strip() or "(none)",
        "\n\n## Recent Decisions\n\n",
        history_tail.strip() or "(none)",
        "\n\n## Items to Triage\n\n",
    ]
    for item in items:
        parts.append(f"### {item.filename}\n\n**Frontmatter:**\n```yaml\n")
        for k, v in item.meta.items():
            parts.append(f"{k}: {v}\n")
        parts.append("```\n\n**Body:**\n")
        parts.append(item.body.strip() or "(empty)")
        parts.append("\n\n---\n\n")
    return "".join(parts)


def call_sonnet(
    items: list[PendingItem],
    system_prompt: str,
    rules_text: str,
    history_tail: str,
    client: Any,
) -> list[Decision]:
    """Call Sonnet once with all items; return typed decisions.

    Raises RuntimeError if the response contains no tool_use block.
    """
    user_message = build_user_message(items, rules_text, history_tail)
    response = client.messages.create(
        model=config.SONNET_MODEL,
        max_tokens=4096,
        system=system_prompt,
        tools=[_SUBMIT_DECISIONS_TOOL],
        tool_choice={"type": "tool", "name": "submit_decisions"},
        messages=[{"role": "user", "content": user_message}],
    )
    for block in response.content:
        if getattr(block, "type", None) == "tool_use" and getattr(block, "name", None) == "submit_decisions":
            raw_decisions = block.input.get("decisions", [])
            return [
                Decision(
                    filename=d["filename"],
                    action=d["action"],
                    reason=d.get("reason", ""),
                    edits=d.get("edits") or {},
                )
                for d in raw_decisions
            ]
    raise RuntimeError("Sonnet response contained no tool_use block named 'submit_decisions'")


def enforce_event_policy(
    decisions: list[Decision],
    items_by_filename: dict[str, PendingItem],
) -> list[Decision]:
    """Belt-and-suspenders: any approved event gets review_required injected."""
    for decision in decisions:
        if decision.action == "approve":
            item = items_by_filename.get(decision.filename)
            if item and item.item_type == "event":
                decision.edits["review_required"] = "true"
    return decisions


def _coerce_edit_value(key: str, raw: str) -> Any:
    if key == "confidence":
        return float(raw)
    if key == "review_required":
        return raw.lower() in ("true", "1", "yes")
    return raw


def apply_edits_to_meta(meta: dict[str, Any], edits: dict[str, str]) -> dict[str, Any]:
    """Apply Sonnet-suggested edits to a metadata dict. Skips unknown keys with a warning."""
    for key, raw_value in edits.items():
        if key not in VALID_EDIT_KEYS:
            print(f"[batch-triage] WARN: unknown edit key {key!r}, skipping", file=sys.stderr)
            continue
        meta[key] = _coerce_edit_value(key, raw_value)
    return meta


def apply_auto_decisions(
    decisions: list[Decision],
    items_by_filename: dict[str, PendingItem],
    pending_dir: Path,
    rejected_dir: Path,
) -> list[AppliedDecision]:
    """Apply approve/reject decisions to disk. Returns one AppliedDecision per handled item."""
    results: list[AppliedDecision] = []
    for decision in decisions:
        item = items_by_filename.get(decision.filename)
        if item is None:
            print(f"[batch-triage] WARN: no item found for {decision.filename!r}, skipping", file=sys.stderr)
            continue
        if decision.action == "approve":
            item.meta = apply_edits_to_meta(item.meta, decision.edits)
            item.meta["status"] = "approved"
            dump_proposal(item.path, item.meta, item.body)
            results.append(AppliedDecision(item.filename, "auto-approved", "auto", decision.reason))
        elif decision.action == "reject":
            item.meta["status"] = "rejected"
            dump_proposal(item.path, item.meta, item.body)
            item.path.rename(rejected_dir / item.filename)
            results.append(AppliedDecision(item.filename, "auto-rejected", "auto", decision.reason))
    return results
