"""Weekly Opus distillation — reads full approval-history.md, overwrites triage-rules.md."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import anthropic

from jarvis import config

_DISTILL_SYSTEM = """\
You are a triage rule distiller for Caleb's personal knowledge system. \
You will receive a history of triage decisions and must produce 5–15 concise rules \
that capture the patterns. Rules should be actionable and specific — no vague platitudes. \
Output only the rules as a markdown bullet list, nothing else. \
Example output format:
- Auto-approve `task` type with a concrete verb + object and confidence >= 0.80
- Reject `project` type with no body or scope detail
"""


def run_distillation(history_path: Path, rules_path: Path, client: Any) -> int:
    """Call Opus with full history and overwrite triage-rules.md. Returns the number of rules written.

    Returns 0 without calling Opus if history is absent or empty.
    If Opus returns empty text, keeps existing rules unchanged.
    """
    if not history_path.exists():
        print("[distill] no history found — skipping distillation")
        return 0

    history_text = history_path.read_text(encoding="utf-8")
    if not history_text.strip():
        print("[distill] no history found — skipping distillation")
        return 0

    response = client.messages.create(
        model=config.OPUS_MODEL,
        max_tokens=2048,
        system=_DISTILL_SYSTEM,
        messages=[{"role": "user", "content": f"Decision history:\n\n{history_text}"}],
    )

    text_block = next((b for b in response.content if getattr(b, "type", None) == "text"), None)
    rules_text = text_block.text.strip() if text_block else ""
    if not rules_text:
        print("[distill] WARN: Opus returned empty text — keeping existing triage-rules.md unchanged")
        return 0

    rules_path.write_text(rules_text + "\n", encoding="utf-8")
    rule_count = sum(1 for line in rules_text.splitlines() if line.strip().startswith("-"))
    return rule_count


def main() -> int:
    client = anthropic.Anthropic()
    count = run_distillation(config.APPROVAL_HISTORY, config.TRIAGE_RULES, client)
    if count > 0:
        print(f"Distillation complete — {count} rules written.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
