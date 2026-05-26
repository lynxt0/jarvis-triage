"""Batch triage agent — Phase 2, SP1. Orchestrates Sonnet-driven approval of Pending items."""
from __future__ import annotations

import sys
import termios
import tty
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

import anthropic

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


def _read_key() -> str:
    """Read a single character from stdin without waiting for Enter. Lowercased."""
    fd = sys.stdin.fileno()
    old_settings = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        ch = sys.stdin.read(1)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
    return ch.lower()


def _print_full_item(item: PendingItem) -> None:
    print("\n  --- Full item ---")
    for key, val in item.meta.items():
        print(f"  {key}: {val}")
    if item.body.strip():
        print()
        print(item.body)
    print("  --- End ---")


def interactive_loop(
    ask_items: list[PendingItem],
    sonnet_reasons: dict[str, str],
    pending_dir: Path,
    rejected_dir: Path,
) -> list[AppliedDecision]:
    """Present each ask-pile item to the user one at a time. Returns applied decisions."""
    results: list[AppliedDecision] = []
    total = len(ask_items)
    for idx, item in enumerate(ask_items, 1):
        reason = sonnet_reasons.get(item.filename, "")
        edited = False
        while True:
            title = item.meta.get("title", item.filename)
            print(f"\n[{idx}/{total}] {item.item_type} — {title!r}  (conf: {item.confidence:.2f})")
            if reason:
                print(f"      Sonnet: {reason}")
            print("  > (a)pprove  (r)eject  (s)kip  (?)expand  (e)dit  : ", end="", flush=True)
            key = _read_key()
            print(key)

            if key == "a":
                item.meta["status"] = "approved"
                dump_proposal(item.path, item.meta, item.body)
                action = "ask→edited+approved" if edited else "ask→approved"
                results.append(AppliedDecision(item.filename, action, "ask", reason))
                break
            elif key == "r":
                item.meta["status"] = "rejected"
                dump_proposal(item.path, item.meta, item.body)
                item.path.rename(rejected_dir / item.filename)
                action = "ask→edited+rejected" if edited else "ask→rejected"
                results.append(AppliedDecision(item.filename, action, "ask", reason))
                break
            elif key == "s":
                results.append(AppliedDecision(item.filename, "ask→skipped", "ask", reason))
                break
            elif key == "?":
                _print_full_item(item)
            elif key == "e":
                edit_field = input("  Edit field (title/type/priority/project/confidence): ").strip()
                value = input(f"  New value for {edit_field!r}: ").strip()
                if edit_field in VALID_EDIT_KEYS:
                    item.meta = apply_edits_to_meta(item.meta, {edit_field: value})
                    dump_proposal(item.path, item.meta, item.body)
                    print(f"  Updated {edit_field!r} = {value!r}")
                    edited = True
                else:
                    print(f"  Unknown field {edit_field!r}, skipping")
            else:
                print("  (unrecognised key — use a/r/s/?/e)")
    return results


def _format_history_line(date_str: str, applied: AppliedDecision) -> str:
    slug = applied.filename.removesuffix(".md")
    reason = f'"{applied.reason}"' if applied.reason and applied.reason != "-" else "-"
    return f"- {date_str} | {slug} | {applied.action} | {reason}\n"


def append_history(history_path: Path, entries: list[AppliedDecision]) -> None:
    """Append one line per decision. File is created if it does not exist."""
    today = date.today().isoformat()
    new_lines = [_format_history_line(today, e) for e in entries]
    existing = history_path.read_text(encoding="utf-8") if history_path.exists() else ""
    history_path.write_text(existing + "".join(new_lines), encoding="utf-8")


def write_batch_log(log_path: Path, decisions: list[AppliedDecision]) -> None:
    """Write a per-run Markdown summary table."""
    now = date.today().isoformat()
    lines = [
        f"# Batch Triage — {now}\n\n",
        "| Time | Filename | Action | Source | Reason |\n",
        "|------|----------|--------|--------|--------|\n",
    ]
    for d in decisions:
        lines.append(f"| {now} | {d.filename} | {d.action} | {d.source} | {d.reason or '-'} |\n")
    log_path.write_text("".join(lines), encoding="utf-8")


def main() -> int:
    """Entry point for jarvis-batch-triage. Returns exit code."""
    config.MEMORY.mkdir(parents=True, exist_ok=True)
    config.VAULT_LOGS.mkdir(parents=True, exist_ok=True)

    pending_items = load_pending_items(config.PENDING)
    if not pending_items:
        print("Nothing to triage.")
        return 0

    seed_triage_rules(config.TRIAGE_RULES)
    rules_text, history_tail = read_memory(config.MEMORY)

    system_prompt = ""
    if config.BATCH_TRIAGE_SKILL_FILE.exists():
        system_prompt = config.BATCH_TRIAGE_SKILL_FILE.read_text(encoding="utf-8")

    sonnet_pile, ask_pile = pre_filter(pending_items)

    all_applied: list[AppliedDecision] = []
    sonnet_reasons: dict[str, str] = {}

    if sonnet_pile:
        client = anthropic.Anthropic(max_retries=2)
        try:
            decisions = call_sonnet(sonnet_pile, system_prompt, rules_text, history_tail, client)
        except Exception as exc:
            print(f"[batch-triage] Sonnet call failed: {exc}", file=sys.stderr)
            return 1

        items_by_filename = {i.filename: i for i in sonnet_pile}
        decisions = enforce_event_policy(decisions, items_by_filename)

        # Warn if Sonnet omitted any items — escalate them so nothing silently stays pending.
        decided_filenames = {d.filename for d in decisions}
        for item in sonnet_pile:
            if item.filename not in decided_filenames:
                print(f"[batch-triage] WARN: Sonnet returned no decision for {item.filename!r} — escalating to ask", file=sys.stderr)
                ask_pile.append(item)

        auto_decisions = [d for d in decisions if d.action != "ask"]
        escalated = [d for d in decisions if d.action == "ask"]

        all_applied.extend(apply_auto_decisions(auto_decisions, items_by_filename, config.PENDING, config.REJECTED))

        for d in escalated:
            sonnet_reasons[d.filename] = d.reason
            if d.filename in items_by_filename:
                ask_pile.append(items_by_filename[d.filename])

    if ask_pile:
        manual = interactive_loop(ask_pile, sonnet_reasons, config.PENDING, config.REJECTED)
        all_applied.extend(manual)

    if all_applied:
        append_history(config.APPROVAL_HISTORY, all_applied)
        log_path = config.VAULT_LOGS / f"{datetime.now().strftime('%Y-%m-%dT%H%M%S')}-batch.md"
        write_batch_log(log_path, all_applied)

    approved = sum(1 for d in all_applied if "approved" in d.action)
    rejected_count = sum(1 for d in all_applied if "rejected" in d.action)
    skipped = sum(1 for d in all_applied if "skipped" in d.action)
    edited = sum(1 for d in all_applied if "edited" in d.action)
    print(f"\nBatch complete — {approved} approved, {rejected_count} rejected, {skipped} skipped, {edited} edited")
    if all_applied:
        print(f"Written to _Jarvis/Logs/{date.today()}-batch.md")

    return 0


if __name__ == "__main__":
    sys.exit(main())
