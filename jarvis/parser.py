"""Frontmatter parse/write — thin wrapper over python-frontmatter."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import frontmatter
import yaml


def load_proposal(path: Path) -> tuple[dict[str, Any], str]:
    """Parse a markdown file with YAML frontmatter. Raises ValueError if frontmatter is missing or invalid."""
    text = path.read_text(encoding="utf-8")
    if not text.lstrip().startswith("---"):
        raise ValueError(f"{path}: no frontmatter delimiter found")
    try:
        post = frontmatter.loads(text)
    except yaml.YAMLError as exc:
        raise ValueError(f"{path}: invalid YAML in frontmatter — {exc}") from exc
    if not post.metadata:
        raise ValueError(f"{path}: frontmatter is empty")
    return dict(post.metadata), post.content


def dump_proposal(path: Path, metadata: dict[str, Any], body: str) -> None:
    post = frontmatter.Post(content=body, **metadata)
    path.write_text(frontmatter.dumps(post) + "\n", encoding="utf-8")
