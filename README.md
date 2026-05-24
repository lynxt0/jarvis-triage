# Jarvis (Phase 1 — Triage Pipeline)

Personal capture → Haiku triage → Obsidian approval → deterministic executor.

**Status:** Phase 1 build complete (`phase-1-v1`). Partial E2E verified.
Full E2E pending three manual setup steps — see the handoff doc.

See the spec and plan in the vault:
- `Claude Resources/Claude MD Files/Jarvis/Jarvis - Architecture Overview v1.md`
- `Claude Resources/Claude MD Files/Jarvis/Jarvis - Phase 1 - Triage Pipeline v1.md`
- `Claude Resources/Claude MD Files/Jarvis/Jarvis - Phase 1 - Implementation Plan v1.md`
- `Claude Resources/Claude MD Files/Jarvis/Jarvis - Phase 1 - Handoff 2026-05-23.md` ← read this first to resume

## Quick start

```bash
source etc/config.sh
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest                 # 37 tests
bin/jarvis-doctor                # environment healthcheck
```

## Capture channels

| Channel | Trigger | Status |
|---|---|---|
| Terminal | `jc <text>` | live |
| Popup | Super+Space (zenity) | live |
| Firefox bookmarklet | bookmark URL = `firefox-bookmarklet.js` | requires manual install |
| Obsidian QuickAdd | hotkey in Obsidian | requires plugin config |

## Background services

- `systemctl --user status jarvis-capture-url.service` — bookmarklet listener on `127.0.0.1:5577`
- `crontab -l` — `*/10 * * * *` triage + executor (offset 30s)
