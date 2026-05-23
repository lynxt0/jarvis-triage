# Jarvis (Phase 1 — Triage Pipeline)

Personal capture → Haiku triage → Obsidian approval → deterministic executor.

See the spec and plan in the vault:
- `Claude Resources/Claude MD Files/Jarvis/Jarvis - Architecture Overview v1.md`
- `Claude Resources/Claude MD Files/Jarvis/Jarvis - Phase 1 - Triage Pipeline v1.md`
- `Claude Resources/Claude MD Files/Jarvis/Jarvis - Phase 1 - Implementation Plan v1.md`

## Quick start

```bash
source etc/config.sh
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
```
