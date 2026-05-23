from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from jarvis.capture import make_filename, slugify, write_capture


def test_slugify_basic() -> None:
    assert slugify("Buy oat milk!") == "buy-oat-milk"


def test_slugify_strips_punctuation_and_lowercases() -> None:
    assert slugify("Mail Theresa her AirPods (urgent)") == "mail-theresa-her-airpods-urgent"


def test_slugify_truncates_to_max_len() -> None:
    assert len(slugify("a " * 200, max_len=40)) <= 40


def test_make_filename_format() -> None:
    ts = datetime(2026, 5, 23, 14, 32, tzinfo=timezone.utc)
    assert make_filename(ts, "buy-oat-milk") == "2026-05-23-1432-buy-oat-milk.md"


def test_write_capture_creates_file_with_frontmatter(fake_vault: Path) -> None:
    path = write_capture(text="buy oat milk", source="zsh")
    assert path.exists()
    contents = path.read_text()
    assert "captured_at:" in contents
    assert "source: zsh" in contents
    assert "buy oat milk" in contents


def test_write_capture_with_url_includes_url_field(fake_vault: Path) -> None:
    path = write_capture(text="Karpathy LLM wiki", source="bookmarklet", url="https://example.com/x")
    contents = path.read_text()
    assert "url: https://example.com/x" in contents
