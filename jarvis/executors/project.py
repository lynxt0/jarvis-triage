"""Project executor — mkdir + scaffold."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def execute(proposal: dict[str, Any], vault: Path) -> None:
    title = proposal["title"].strip()
    if not title or title in (".", "..") or "/" in title or ".." in title or "\x00" in title:
        raise ValueError(f"invalid project title: {title!r}")
    project_dir = vault / "10_Projects" / title
    if project_dir.exists():
        return
    project_dir.mkdir(parents=True)
    now = datetime.now(timezone.utc).astimezone().isoformat()
    index = (
        f"---\n"
        f"type: project\n"
        f"title: {title}\n"
        f"created_at: {now}\n"
        f"status: active\n"
        f"---\n\n"
        f"# {title}\n\n"
        f"## Overview\n\n"
        f"## Open questions\n\n"
    )
    (project_dir / "index.md").write_text(index, encoding="utf-8")
    (project_dir / "tasks.md").write_text(f"# Tasks — {title}\n\n", encoding="utf-8")
    (project_dir / "notes.md").write_text(f"# Notes — {title}\n\n", encoding="utf-8")
