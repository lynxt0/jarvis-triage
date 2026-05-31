#!/usr/bin/env bash
# Single source of truth for paths. Sourced by every bash entry point.
export JARVIS_ROOT="${JARVIS_ROOT:-$HOME/jarvis}"
export JARVIS_VAULT="${JARVIS_VAULT:-$HOME/Desktop/vault-ready/My Second Brain}"
export JARVIS_INBOX="$JARVIS_VAULT/00_Inbox/captures"
export JARVIS_PROCESSED="$JARVIS_INBOX/_processed"
export JARVIS_PROPOSALS="$JARVIS_VAULT/_Jarvis/Proposed"
export JARVIS_PENDING="$JARVIS_PROPOSALS/Pending"
export JARVIS_DONE="$JARVIS_PROPOSALS/Done"
export JARVIS_FAILED="$JARVIS_PROPOSALS/Failed"
export JARVIS_REJECTED="$JARVIS_PROPOSALS/Rejected"
export JARVIS_LOGS="$JARVIS_ROOT/logs"
export JARVIS_RUN="$JARVIS_ROOT/run"
export JARVIS_VENV="$JARVIS_ROOT/.venv"
export JARVIS_PYTHON="$JARVIS_VENV/bin/python"
export JARVIS_HAIKU_MODEL="claude-haiku-4-5-20251001"
export JARVIS_CAPTURE_PORT="${JARVIS_CAPTURE_PORT:-5578}"
export JARVIS_SONNET_MODEL="claude-sonnet-4-6"
export JARVIS_OPUS_MODEL="claude-opus-4-7"
export JARVIS_MEMORY="$JARVIS_VAULT/_Jarvis/Memory"

# Triage skill files. Prefer the in-repo copies under $JARVIS_ROOT/skills/
# (shipped with the repo so a fresh clone works out of the box) and fall back
# to the legacy ~/.claude/skills/... location for existing setups.
if [ -f "$JARVIS_ROOT/skills/jarvis-triage/SKILL.md" ]; then
  export JARVIS_SKILL_FILE="${JARVIS_SKILL_FILE:-$JARVIS_ROOT/skills/jarvis-triage/SKILL.md}"
else
  export JARVIS_SKILL_FILE="${JARVIS_SKILL_FILE:-$HOME/.claude/skills/jarvis-triage/SKILL.md}"
fi
if [ -f "$JARVIS_ROOT/skills/jarvis-batch-triage/SKILL.md" ]; then
  export JARVIS_BATCH_TRIAGE_SKILL="${JARVIS_BATCH_TRIAGE_SKILL:-$JARVIS_ROOT/skills/jarvis-batch-triage/SKILL.md}"
else
  export JARVIS_BATCH_TRIAGE_SKILL="${JARVIS_BATCH_TRIAGE_SKILL:-$HOME/.claude/skills/jarvis-batch-triage/SKILL.md}"
fi
