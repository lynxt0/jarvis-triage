"""Capture file creation — slug, filename, write."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jarvis import config
from jarvis.parser import dump_proposal

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def slugify(text: str, max_len: int = 50) -> str:
    lowered = text.lower().strip()
    slug = _SLUG_RE.sub("-", lowered).strip("-")
    if len(slug) > max_len:
        slug = slug[:max_len].rstrip("-")
    return slug or "untitled"


def make_filename(captured_at: datetime, slug: str) -> str:
    return f"{captured_at.strftime('%Y-%m-%d-%H%M')}-{slug}.md"


def _unique_path(directory: Path, filename: str) -> Path:
    """Return a non-existing path in `directory`, appending -2, -3, ... before the .md extension on collision."""
    target = directory / filename
    if not target.exists():
        return target
    stem, suffix = target.stem, target.suffix
    n = 2
    while True:
        candidate = directory / f"{stem}-{n}{suffix}"
        if not candidate.exists():
            return candidate
        n += 1


def write_capture(
    text: str,
    source: str,
    url: str | None = None,
    selected_text: str | None = None,
    captured_at: datetime | None = None,
) -> Path:
    """Write a capture file to JARVIS_INBOX and return its path."""
    if captured_at is None:
        captured_at = datetime.now(timezone.utc).astimezone()
    slug = slugify(text)
    filename = make_filename(captured_at, slug)
    config.INBOX.mkdir(parents=True, exist_ok=True)
    target = _unique_path(config.INBOX, filename)
    metadata: dict[str, Any] = {
        "captured_at": captured_at.isoformat(),
        "source": source,
    }
    if url is not None:
        metadata["url"] = url
    if selected_text is not None:
        metadata["selected_text"] = selected_text
    dump_proposal(target, metadata, text + "\n")
    return target
