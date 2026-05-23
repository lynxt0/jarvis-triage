"""File-append executors: shopping, question, resource, task."""
from __future__ import annotations

from pathlib import Path
from typing import Any


def _append_line(path: Path, line: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(f"# {path.stem}\n\n", encoding="utf-8")
    with path.open("a", encoding="utf-8") as fh:
        fh.write(line.rstrip("\n") + "\n")


def execute_shopping(proposal: dict[str, Any], vault: Path) -> None:
    title = proposal["title"]
    qty = int(proposal.get("quantity", 1))
    _append_line(vault / "20_Areas/Shopping.md", f"- [ ] {title} (×{qty})")


def execute_question(proposal: dict[str, Any], vault: Path) -> None:
    _append_line(vault / "30_Resources/Questions.md", f"- [ ] {proposal['title']}")


def execute_resource(proposal: dict[str, Any], vault: Path) -> None:
    title = proposal["title"]
    url = proposal.get("url")
    line = f"- [{title}]({url})" if url else f"- {title}"
    _append_line(vault / "30_Resources/Inbox.md", line)


def execute_task(proposal: dict[str, Any], vault: Path) -> None:
    title = proposal["title"]
    project = proposal.get("project") or "_Unsorted"
    priority = proposal.get("priority", "normal")
    target = vault / "10_Projects" / project / "tasks.md"
    prefix = "(high) " if priority == "high" else ""
    _append_line(target, f"- [ ] {prefix}{title}")
