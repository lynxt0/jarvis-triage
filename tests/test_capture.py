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


def test_slugify_returns_untitled_for_all_punctuation() -> None:
    assert slugify("!!!") == "untitled"
    assert slugify("") == "untitled"


def test_write_capture_handles_same_minute_collision(fake_vault: Path) -> None:
    ts = datetime(2026, 5, 23, 14, 32, tzinfo=timezone.utc)
    a = write_capture(text="oat milk", source="zsh", captured_at=ts)
    b = write_capture(text="oat milk", source="zsh", captured_at=ts)
    c = write_capture(text="oat milk", source="zsh", captured_at=ts)
    assert a.name == "2026-05-23-1432-oat-milk.md"
    assert b.name == "2026-05-23-1432-oat-milk-2.md"
    assert c.name == "2026-05-23-1432-oat-milk-3.md"
    assert a.exists() and b.exists() and c.exists()
