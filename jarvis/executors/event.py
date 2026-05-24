"""Event executor — wraps gcalcli."""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any


def execute(proposal: dict[str, Any], vault: Path) -> None:
    title = proposal["title"]
    when = proposal["when"]  # KeyError if missing — caught by main loop
    duration = int(proposal.get("duration_min", 30))
    cmd = [
        "gcalcli",
        "add",
        "--noprompt",
        "--calendar", "ratterycaleb@gmail.com",
        "--title", str(title),
        "--when", str(when),
        "--duration", str(duration),
    ]
    location = proposal.get("location")
    if location:
        cmd += ["--where", str(location)]
    description = proposal.get("description") or proposal.get("body")
    if description:
        cmd += ["--description", str(description)]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"gcalcli failed (exit {result.returncode}): {result.stderr.strip()}")
