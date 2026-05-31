# Jarvis — Triage Pipeline

Personal capture → Haiku triage → Obsidian approval → deterministic executor.

Drop a quick thought into an inbox folder. A Claude Haiku agent classifies it
and writes a structured proposal into your Obsidian vault. You review and
approve in Obsidian. An executor then performs the deterministic action
(file the note, append to a log, etc.).

## Prerequisites

- **OS:** Linux (developed on Ubuntu; macOS likely works for the core CLI flow,
  but the systemd capture service is Linux-only).
- **Python:** 3.11+
- **Claude Code CLI** installed and signed in: <https://docs.claude.com/claude-code>.
  The core triage loop shells out to `claude` and uses whatever auth you've set
  up there (OAuth / Pro / Max plan all fine — **no API key needed for the daily
  flow**).
- **Obsidian vault** — any folder works; you point Jarvis at it via env var.

### Optional — only if you want batch triage or weekly distillation

Two ancillary commands call the Anthropic Python SDK directly (the SDK doesn't
accept OAuth tokens), so they need a billed API key:

- `bin/jarvis-batch-triage` — interactive Sonnet-driven batch approval
- `bin/jarvis-distill` — weekly Opus distillation of approval history into rules

If you want either of those, set `ANTHROPIC_API_KEY` in your shell. If you only
use the core capture → triage → execute loop, you can ignore this entirely.

## Setup on a new machine

### 1. Clone and install

```bash
git clone https://github.com/lynxt0/jarvis-triage.git ~/jarvis
cd ~/jarvis
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

### 2. Point Jarvis at your vault

Edit `etc/config.sh` (or export these before sourcing it) so they match your
machine. The only one you *must* set is the vault path:

```bash
export JARVIS_VAULT="$HOME/path/to/your/obsidian-vault"
```

All other paths derive from `JARVIS_ROOT` (defaults to `~/jarvis`) and
`JARVIS_VAULT`. Source the config in every shell that runs Jarvis commands:

```bash
source ~/jarvis/etc/config.sh
```

(Add that line to `~/.bashrc` / `~/.zshrc` if you want it always available.)

### 3. Bootstrap vault folders

Jarvis writes to a specific folder layout inside your vault. Create it once:

```bash
source ~/jarvis/etc/config.sh
mkdir -p "$JARVIS_INBOX" "$JARVIS_PROCESSED" \
         "$JARVIS_PENDING" "$JARVIS_DONE" \
         "$JARVIS_FAILED" "$JARVIS_REJECTED" \
         "$JARVIS_MEMORY"
```

### 4. Healthcheck

```bash
bin/jarvis-doctor
```

This verifies the venv, vault folders, skill files, and Claude CLI are all
reachable. Fix anything it flags before continuing.

### 5. Run the tests (optional but recommended)

```bash
.venv/bin/pytest
```

## Daily use

1. Capture a thought (any channel below — terminal is the simplest).
2. Run `bin/jarvis-triage`. The Haiku agent reads `$JARVIS_INBOX` and writes a
   proposal into `$JARVIS_PENDING`.
3. Open the proposal in Obsidian, review, and toggle the approval field.
4. Run `bin/jarvis-execute` to apply approved proposals.

### Capture channels

| Channel             | Trigger                                 | Notes                              |
|---------------------|-----------------------------------------|------------------------------------|
| Terminal            | `bin/jc <text>`                         | works out of the box               |
| Popup (Linux)       | `bin/jarvis-capture-popup`              | needs `zenity` + a WM keybind      |
| Firefox bookmarklet | bookmark URL = `firefox-bookmarklet.js` | needs the systemd service (below)  |
| Obsidian QuickAdd   | hotkey in Obsidian                      | needs QuickAdd plugin config       |

### Optional: bookmarklet listener (Linux + systemd)

```bash
mkdir -p ~/.config/systemd/user
cp etc/jarvis-capture-url.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now jarvis-capture-url.service
```

This exposes `127.0.0.1:5578` (override with `JARVIS_CAPTURE_PORT`) so the
Firefox bookmarklet can POST captures.

### Optional: scheduled triage

The simplest path is a user cron entry that runs triage every few minutes:

```cron
*/5 * * * * /bin/bash -lc 'source $HOME/jarvis/etc/config.sh && $HOME/jarvis/bin/jarvis-triage >> $JARVIS_LOGS/triage.log 2>&1'
```

## Repo layout

```
bin/        # shell entry points (jc, jarvis-triage, jarvis-execute, etc.)
etc/        # config.sh (single source of truth for paths), systemd unit
jarvis/     # python package (capture, triage, execute modules)
skills/     # Claude Code skill files used as system prompts for Haiku
tests/      # pytest suite
```

## Configuration reference

All paths and model IDs live in `etc/config.sh`. The values you'll most likely
want to change:

| Env var               | Purpose                          | Default                                 |
|-----------------------|----------------------------------|-----------------------------------------|
| `JARVIS_VAULT`        | Path to your Obsidian vault      | `~/Desktop/vault-ready/My Second Brain` |
| `JARVIS_ROOT`         | Where this repo is checked out   | `~/jarvis`                              |
| `JARVIS_CAPTURE_PORT` | Bookmarklet listener port        | `5578`                                  |
| `JARVIS_HAIKU_MODEL`  | Triage model ID                  | `claude-haiku-4-5-20251001`             |

## Troubleshooting

- **`triage skill not found`** — confirm `skills/jarvis-triage/SKILL.md` exists
  in your clone. The config falls back to `~/.claude/skills/jarvis-triage/`
  if the in-repo copy is missing.
- **Nothing happens after running `jarvis-triage`** — check `$JARVIS_LOGS/`
  and make sure `$JARVIS_INBOX` actually has `.md` capture files in it.
- **`claude: command not found`** — install Claude Code and sign in:
  <https://docs.claude.com/claude-code>.
