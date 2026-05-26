# Batch Triage Agent — Design Spec

**Date:** 2026-05-26
**Phase:** Jarvis Phase 2, SP1
**Status:** Approved

---

## Overview

Replace manual approval of Pending items with a Sonnet-driven interactive session that learns preferences over time. A single `jbt` invocation processes all pending items: auto-deciding obvious cases, pausing to ask about ambiguous ones, and logging every decision to feed a weekly learning loop.

---

## Architecture

### Approach selected

Pure Python + Anthropic SDK (tool_use). Sonnet is called once per batch run with a structured tool that returns a typed JSON array of decisions. Python owns all file mutations and the interactive prompt loop. Phase 1 code is untouched.

### File layout

```
~/jarvis/
├── bin/
│   ├── jarvis-batch-triage        # bash wrapper — sources config.sh, acquires lock
│   └── jarvis-distill             # bash wrapper — sources config.sh, calls distill
├── jarvis/
│   ├── batch_triage.py            # main orchestration logic
│   └── distill.py                 # weekly Opus distillation
├── tests/
│   ├── test_batch_triage.py
│   └── test_distill.py
└── etc/
    └── config.sh                  # extended: JARVIS_SONNET_MODEL, JARVIS_MEMORY

~/.claude/skills/
└── jarvis-batch-triage/
    └── SKILL.md                   # Sonnet system prompt (read as string, not CLI skill)

vault/_Jarvis/
├── Memory/
│   ├── approval-history.md        # append-only decision log
│   └── triage-rules.md            # distilled rules, human-editable
├── Logs/
│   └── YYYY-MM-DD-batch.md        # per-run summary
└── Pending Summary.md             # Dataview dashboard
```

---

## Component Specs

### `config.sh` extensions

Two new exports (additive only):

```bash
export JARVIS_SONNET_MODEL="claude-sonnet-4-5-20251001"
export JARVIS_MEMORY="$JARVIS_VAULT/_Jarvis/Memory"
export JARVIS_BATCH_TRIAGE_SKILL="$HOME/.claude/skills/jarvis-batch-triage/SKILL.md"
```

### `bin/jarvis-batch-triage`

- Sources `etc/config.sh`
- Acquires `$JARVIS_RUN/batch-triage.lock` via `flock -n` (exits 0 if already running)
- Calls `exec "$JARVIS_PYTHON" -m jarvis.batch_triage "$@"`
- Interactive — must be run in a TTY

### `bin/jarvis-distill`

- Sources `etc/config.sh`
- No lock needed (idempotent, non-interactive)
- Calls `exec "$JARVIS_PYTHON" -m jarvis.distill "$@"`

### `jarvis/batch_triage.py`

**Responsibilities:** read pending items, pre-filter, call Sonnet, run interactive loop, apply decisions, write logs.

#### Pre-filter (before Sonnet call)

```
confidence < 0.60  →  ask pile (Sonnet never sees these, saves tokens)
confidence ≥ 0.60  →  passed to Sonnet for evaluation
```

If `Pending/` is empty: print `Nothing to triage.` and exit 0.

#### Sonnet call

Single API call using `tool_use`. Tool definition:

```python
{
    "name": "submit_decisions",
    "description": "Submit triage decisions for all pending items.",
    "input_schema": {
        "type": "object",
        "properties": {
            "decisions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "filename": {"type": "string"},
                        "action":   {"enum": ["approve", "reject", "ask"]},
                        "reason":   {"type": "string"},
                        "edits": {
                            "type": "object",
                            "additionalProperties": {"type": "string"}
                        }
                    },
                    "required": ["filename", "action", "reason"]
                }
            }
        },
        "required": ["decisions"]
    }
}
```

**User message content:**

1. Full contents of `triage-rules.md` (empty string if absent)
2. Last 30 lines of `approval-history.md` (empty string if absent)
3. Per item: filename, full frontmatter, body

**Post-call enforcement (Python, not Sonnet):**

- Any item with `type: event` that Sonnet marks `approve` gets `review_required: true` injected into its `edits`, regardless of what Sonnet returned. Events are always flagged.

#### Decision application

| Action | Steps |
|--------|-------|
| `approve` | Apply `edits` to frontmatter (schema-validated), set `status: approved`, leave in `Pending/` |
| `reject` | Set `status: rejected`, move to `Rejected/` |
| `ask` | Queue for interactive loop |

#### Interactive loop

Items in the `ask` pile (pre-filtered + Sonnet-escalated) are presented one at a time:

```
[3/7] task — "How to start SkyrimTogether"  (conf: 0.52)
      Sonnet: unclear if task or question, no action verb
  > (a)pprove  (r)eject  (s)kip  (?)expand  (e)dit  : _
```

Key behaviours:

- **`a`** — `status: approved`, leave in `Pending/`
- **`r`** — `status: rejected`, move to `Rejected/`
- **`s`** — leave untouched in `Pending/` (deferred to next batch run)
- **`?`** — print full `## Proposed action` / `## Reasoning` / `## Original capture` inline, re-show prompt
- **`e`** — sub-prompt `Edit field (title/type/priority/project):` then `New value:`, apply to frontmatter, re-show prompt for same item

#### History trimming

Before passing `approval-history.md` to Sonnet, Python reads up to 30 lines from the tail. The file on disk is never truncated unless it exceeds 200 lines, at which point the top entries are dropped to keep the last 60 (preserving all recent signal).

#### Post-run output

Terminal summary:

```
Batch complete — 14 approved, 3 rejected, 2 skipped, 2 edited
Written to _Jarvis/Logs/2026-05-26-batch.md
```

Batch log at `_Jarvis/Logs/YYYY-MM-DD-batch.md` — table of every decision (auto + manual) with timestamp and reason string.

---

### `jarvis/distill.py`

**Responsibilities:** read `approval-history.md`, call Opus, overwrite `triage-rules.md`.

- Reads the full `approval-history.md` (no trimming — Opus sees everything)
- Single Opus call with an inline system prompt (no separate skill file — the distiller's instructions are simple enough to live in the module)
- Overwrites `triage-rules.md` with 5–15 rules
- Prints `Distillation complete — N rules written.` to stdout

**First-run seed:** if `triage-rules.md` does not exist at all, `batch_triage.py` creates it with three starter rules before making any Sonnet call:

```markdown
- Reject `project` type with no body detail beyond a vague title
- Auto-approve `task` type with a concrete verb + object and confidence ≥ 0.80
- Always flag `event` type with review_required: true
```

---

### `approval-history.md` format

Append-only. One line per decision:

```
- 2026-05-26 | task-how-to-start-skyrimtogether | ask→rejected | "no action verb, reads like a question"
- 2026-05-26 | project-summoners-war-bot | auto-rejected | "no scope, vague title"
- 2026-05-26 | task-add-veo-api-key | auto-approved | -
```

Fields: `date | filename-slug | decision-source | reason`

`decision-source` values: `auto-approved`, `auto-rejected`, `ask→approved`, `ask→rejected`, `ask→skipped`, `ask→edited+approved`, `ask→edited+rejected`

---

### `~/.claude/skills/jarvis-batch-triage/SKILL.md`

Used as a system prompt string (read by Python, not invoked via `claude` CLI). Instructs Sonnet to:

- Apply rules from `triage-rules.md` strictly
- Prefer `ask` over `reject` when uncertain — Caleb decides on true ambiguity
- Never auto-approve `event` type (Python enforces this too, belt-and-suspenders)
- Return decisions for every item passed — no omissions
- Keep `reason` to one sentence

---

### `_Jarvis/Pending Summary.md`

Created once during setup. Never overwritten by the agent.

```markdown
---
type: dashboard
---

# Pending Summary

## All pending

​```dataview
TABLE type, confidence, file.ctime as "Captured"
FROM "_Jarvis/Proposed/Pending"
WHERE status = "pending"
SORT file.ctime ASC
​```

## Needs review (events)

​```dataview
TABLE type, confidence, file.ctime as "Captured"
FROM "_Jarvis/Proposed/Pending"
WHERE review_required = true
​```
```

---

### Cron addition

Appended to `etc/crontab.txt` and installed:

```
# Weekly Opus distillation — Sunday 02:00
0 2 * * 0 $HOME/jarvis/bin/jarvis-distill >> $HOME/jarvis/logs/distill.log 2>&1
```

`jarvis-batch-triage` is **not** cron-scheduled — demand-only.

### Shell alias

Added to `~/.zshrc`:

```zsh
jbt() { ~/jarvis/bin/jarvis-batch-triage "$@" }
```

---

## Data Flow

```
jbt
 └─ jarvis-batch-triage (bash)
     └─ batch_triage.py
         ├─ read Pending/*.md
         ├─ pre-filter: conf < 0.60 → ask pile
         ├─ read triage-rules.md + approval-history.md (last 30 lines)
         ├─ Sonnet tool_use call → decisions[]
         ├─ enforce review_required on events
         ├─ apply auto decisions (approve/reject)
         ├─ interactive loop for ask pile
         ├─ append to approval-history.md
         └─ write _Jarvis/Logs/YYYY-MM-DD-batch.md

cron (Sunday 02:00)
 └─ jarvis-distill (bash)
     └─ distill.py
         ├─ read approval-history.md
         ├─ Opus call → rules text
         └─ overwrite triage-rules.md
```

---

## Error Handling

- **Sonnet call fails** — print error, exit non-zero. No partial writes. Pending items untouched.
- **Malformed frontmatter on a pending item** — skip item, print warning, continue batch. Do not quarantine (that's execute.py's job).
- **`edits` contains unknown frontmatter key** — log warning, skip that specific edit, apply the rest.
- **Distill produces no rules** — keep existing `triage-rules.md` unchanged, print warning.

---

## Success Criteria

- `jbt` runs end-to-end on the current 21 items
- Manual touches drop below 20% of items per batch run after two weeks
- Zero false-approvals on `event` type
- After 2 weeks, auto-approve decisions match expected outcome ≥ 85% of the time
- Two consecutive batch runs each take < 2 minutes total interaction
- `Pending Summary.md` loads in < 1s in Obsidian

---

## Out of Scope

- Acting on Done items (SP2)
- Autonomous execution (SP3)
- Re-triaging items already in Done / Failed / Rejected
- Modifying Phase 1 triage logic
