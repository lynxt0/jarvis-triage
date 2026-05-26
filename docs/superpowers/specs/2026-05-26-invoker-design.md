# Invoker — Agentic OS Design (v0)

**Status:** Design approved (brainstorm); pre-implementation plan.
**Date:** 2026-05-26
**Author:** Caleb (with Claude as design partner)
**Supersedes:** "Jarvis Phase 2-5" placeholder. Phase 1 (triage pipeline, shipped at tag `phase-1-shipped`) is retrofitted onto Invoker as the first set of registered agents.

---

## 1. Summary

Invoker is a kernel-first agentic operating system that runs as an autonomous Python daemon (`invokerd`) on Caleb's machine. A long-running commander process plans, spawns, and supervises agent teams to pursue goals — drafting morning briefs, triaging captures, executing approved side effects, conducting research — within strict per-task contracts (goal, budget, tier ceiling, allowed tools). Existing Jarvis Phase 1 components (capture channels, triage, executors) become the first agents registered in the kernel.

Invoker is deliberately structured around three layers:

- **Kernel** — eight components (Identity, Memory, Agent Registry, Task Queue, Scheduler, Orchestrator, Guardrails, Ledger). Stable, slow-changing. Built once, well.
- **Agents & tools** — composable, disposable units the orchestrator spawns per task. Each gets an isolated context.
- **Surfaces** — how Caleb interacts: capture inputs, scheduled outputs (briefs), and a local web control centre at `http://127.0.0.1:5577`.

The design is shaped by seven named failure modes (unauthorised side effects, silent infinite loops, context bleed, goal drift, cost spirals, lost visibility, memory rot). Each has a structural defence owned by a specific component.

## 2. Goals & non-goals

### v0 goals (definition of done)

All four must be true:

1. Cron fires at 06:25; by 06:30 a morning brief is in the vault, written by a plan that spawned 3 subagents under budget, all Tier-1, no manual intervention.
2. `inv "lunch with Sam Wed 1pm"` produces a Tier-2 proposal in the web app; clicking Approve creates the calendar event; the full chain is in the audit log.
3. `http://127.0.0.1:5577` shows live state — running tasks, queue, today's cost burn per project, and a working Kill button per task.
4. `touch ~/invoker/STOP` halts every running task within ~1 second.

### Non-goals (explicit, for v0)

- Voice surface
- Parallel top-level tasks (deferred to v0.1; schema supports it)
- LLM-based output evaluation / feedback loop
- Self-modification by the commander
- Custom agents beyond morning-brief subagents and Phase 1 executors
- Multi-user / web app auth (bound to `127.0.0.1`)
- Mobile UI
- Cost charts (text breakdown only in v0)

## 3. Three-layer architecture

```
SURFACES         capture (inv CLI / popup / bookmarklet / QuickAdd)
                 morning brief (scheduled output to vault)
                 web control centre (http://127.0.0.1:5577)
                 ─────────────────────────────────────
KERNEL           invokerd (Python daemon, systemd user service)
                 1. Identity         2. Memory
                 3. Agent Registry   4. Task Queue
                 5. Scheduler        6. Orchestrator
                 7. Guardrails       8. Ledger
                 ─────────────────────────────────────
AGENTS & TOOLS   spawned on demand by Orchestrator
                 - via Anthropic SDK (one-shots: triage, classify, draft)
                 - via Claude Agent SDK in-process (tool-using, multi-step)
                 each receives: contract + tool subset + budget
                 each returns: result + summary + cost
```

### Substrate decisions

| Concern | Choice |
|---|---|
| Runtime | Python daemon `invokerd`, systemd user service |
| LLM access | `anthropic` SDK for one-shots; Claude Agent SDK in-process for agentic tasks. **Never** `claude -p` subprocess from inside the daemon. |
| State | SQLite (WAL mode, busy-timeout, retry-on-busy) at `~/invoker/var/invoker.db` |
| Per-task working state | `~/invoker/var/tasks/<task-id>/journal.md` (append-only) + `result.json` |
| Capture HTTP port | `127.0.0.1:5577` (existing Phase 1 port, expanded for web app + capture API) |
| Web UI | FastAPI + Jinja2 + HTMX + Tailwind, SSE for live updates. Single process — served by `invokerd`. |
| Kill switch | `~/invoker/STOP` file presence checked every loop tick |

**Billing model:** Anthropic Console (per-token), **separate from Claude Max ($100/mo subscription)**. Max covers Caleb's interactive use; the daemon's autonomous agent calls hit Console credit. Caps are set against Console budget.

## 4. Kernel components

### 4.1 Identity

- `identity/caleb.md` — Karpathy-style structured wiki of facts about Caleb: principles, current goals, preferences, key relationships, decisions+rationale (append-only). Hand-edited by Caleb. Always loaded as the first context block of every agent.
- `identity/invoker.md` — the commander's own self-definition: role, authority bounds, escalation rules, refusal posture. Hand-edited by Caleb.
- API: `identity.caleb() -> str`, `identity.invoker() -> str`.
- v0 constraint: commander may *propose* identity edits (Tier-2 proposal); never silent-edits.

### 4.2 Memory

Three tiers, deliberately separated:

- **Identity** (4.1) — slow-changing, always loaded.
- **Auto-memory** — existing `~/.claude/projects/-home-caleb/memory/` system. Passed through; not modified by Invoker in v0.
- **Vault-as-tool** — Obsidian vault accessed via `vault.grep(pattern, path?)` and `vault.read(path, range?)` tools. **Never auto-loaded.** Agents fetch on demand.

API: `memory.identity()`, `memory.recall(query) -> list[Excerpt]`, `memory.note(fact, type)` (deferred to v0.1).

**Hard constraint:** no embeddings, no vector store. Agentic search (grep/read) only. Rationale: accuracy, transparency, Anthropic's documented preference, and consistency with how Caleb's auto-memory already works.

### 4.3 Agent Registry

- `agents/*.md` — one markdown file per agent. Frontmatter defines: `name`, `purpose`, `tier_ceiling`, `default_model` (haiku|sonnet|opus), `allowed_tools`, `default_budget`, `output_schema`. Body is the system prompt.
- Loaded into SQLite `agents` table on startup. Hot-reload on file change deferred to v0.1.
- Phase 1's executors register here as first entries: `triage-classifier`, `vault-writer`, `calendar-adder`, `shopping-writer`, `question-writer`, `resource-writer`, `project-task-writer`.
- API: `registry.find(capability) -> [AgentDef]`, `registry.get(name) -> AgentDef`.

### 4.4 Task Queue

SQLite table:

```sql
CREATE TABLE tasks (
  id TEXT PRIMARY KEY,
  parent_id TEXT REFERENCES tasks(id),
  project_id TEXT,
  goal TEXT NOT NULL,
  contract_json TEXT NOT NULL,
  status TEXT NOT NULL,     -- queued|planning|executing|awaiting_approval|done|halted|failed
  tier_ceiling INTEGER NOT NULL,
  created_at INTEGER NOT NULL,
  claimed_at INTEGER,
  completed_at INTEGER,
  halt_reason TEXT
);
CREATE INDEX idx_tasks_status ON tasks(status);
CREATE INDEX idx_tasks_parent ON tasks(parent_id);
```

API: `queue.enqueue(contract) -> task_id`, `queue.claim() -> Task | None`, `queue.update(id, **fields)`, `queue.tree(root_id) -> list[Task]`.

**v0 invariant:** at most one task with `status='executing'` AND `parent_id IS NULL` at any time. Subagent tasks (with `parent_id`) can be parallel. Enforced in `claim()`.

### 4.5 Scheduler

The asyncio event loop inside `invokerd`. Trigger sources:

- **Cron triggers** — `scheduler.cron(expr, callback)`. Replaces the existing `crontab -l` Phase 1 entries.
- **File events** — vault changes via `watchdog`; new captures in inbox.
- **HTTP** — POSTs to `/capture`, `/inv` from CLI, popup, bookmarklet, QuickAdd.
- **Self-scheduled callbacks** — `scheduler.at(when, callback)` for "check back in 1hr" patterns.

Translates each trigger into `queue.enqueue(...)`. **Never executes work directly.**

### 4.6 Orchestrator

Long-running asyncio worker. Claims one top-level task at a time, runs:

```
1. Load identity + task contract
2. PLAN (Claude Agent SDK, Sonnet by default):
   - decompose goal into steps
   - pick agents from registry per step
   - write plan to task journal
3. LOOP over steps:
   - guardrails.classify(action) → tier
   - guardrails.allow(tier, contract) → allow|propose|block
   - allow:    spawn agent, record cost, append to journal
   - propose:  write to proposal queue, park task status=awaiting_approval
   - block:    halt task, page Caleb, log reason
4. CHECKPOINT every N steps OR M tokens:
   - dedicated Haiku call (not a registered agent — a special-purpose, schema-constrained
     `messages.create` returning `{progress: bool, drift: bool, reason: str}`)
   - cheap (~$0.0005/check), separate from the worker model so it can't rationalise its
     own thrashing
   - halts on: drift detected | no progress 3× | budget exhausted | turn limit
5. COMPLETE: write deliverable, close task, audit-log entry
```

Only this component calls the Claude Agent SDK. Everything else uses raw Anthropic SDK or no LLM at all.

### 4.7 Guardrails

**Pure Python — no LLM in this layer.** Rationale: an agent can argue with a model, never with code.

- `guardrails.classify(action: ActionDescriptor) -> Tier`
- `guardrails.allow(tier: Tier, contract: Contract) -> Decision`  (one of `allow`, `propose`, `block`)
- Every tool given to an agent is wrapped; the call passes through `allow()` before any side effect fires.
- Kill switch: `~/invoker/STOP` checked on every orchestrator loop tick.

**Tier definitions (config in `etc/guardrails.toml`):**

| Tier | Description | Default policy |
|---|---|---|
| 0 | Read-only research; drafts in memory | allow |
| 1 | Reversible local writes to vault, local files | allow + logged |
| 2 | External side effects: calendar add, email send, paid 3rd-party API | propose (web app approval) |
| 3 | Destructive, irreversible, > $X spend, modify own config | block — explicit human ask |

### 4.8 Ledger

Three append-only sub-stores:

- **Audit log** (SQLite `events`) — every decision, tool call, tier classification, approval/denial. Decisions and outputs, **not raw transcripts.**
- **Cost tracker** (SQLite `costs`) — per task, per agent, per model, input+output tokens, $ cost. Indexed by `task_id` and `project_id`.
- **Per-task journals** (`var/tasks/<id>/journal.md`) — the agent's working scratchpad, append-on-every-step. Enables context-loss recovery and powers the web app's task detail view.

**Budget API:** `ledger.can_spend(amount, project_id?) -> bool` consults daily/weekly/monthly caps + per-project caps + the current task's contract budget. **Wraps `anthropic.messages.create`** — the orchestrator literally cannot bypass it.

**Daemon-level caps (config in `etc/budgets.toml`):**

| Cap | Default | Behaviour on hit |
|---|---|---|
| daily | TBD (Caleb to set; suggest $1) | no new top-level tasks until midnight |
| weekly | TBD (suggest $5) | no new top-level tasks until Monday |
| monthly | TBD (suggest $15) | daemon enters READ-ONLY mode |

Caleb to set actual numbers based on Anthropic Console budget tolerance.

## 5. Task lifecycle & data flow

### 5.1 The Contract

Every task carries a JSON contract, stored in `tasks.contract_json`, passed verbatim to the spawned agent:

```json
{
  "id": "task-2026-05-26-0001",
  "parent_id": null,
  "project_id": "invoker-build" | "bbc" | "study" | null,
  "goal": "Draft morning brief for 2026-05-27",
  "success_criteria": ["covers calendar", "covers inbox triage results", "≤400 words"],
  "tier_ceiling": 2,
  "budget": { "max_usd": 0.25, "max_turns": 20, "max_wallclock_s": 180 },
  "allowed_tools": ["vault.read", "vault.grep", "calendar.list", "memory.recall"],
  "deadline": "2026-05-27T06:30:00+10:00",
  "deliverable_path": "00_Inbox/briefs/2026-05-27-morning.md"
}
```

**Invariants:**
- `tier_ceiling` is enforced at tool-wrap time. An agent whose contract says `tier_ceiling: 1` literally cannot fire a Tier-2 tool.
- Subagent contracts can only **narrow** their parent's `allowed_tools` and `budget`, never widen. Capability narrows-not-widens going down the tree.
- `project_id` is propagated to the cost tracker for per-project billing visibility.

### 5.2 End-to-end lifecycle

```
TRIGGER (cron / file / HTTP / self-scheduled)
    │
    ▼
SCHEDULER → queue.enqueue(contract)                    [status=queued]
    │
    ▼
ORCHESTRATOR claims one top-level task                 [status=planning]
    │
    ▼
PLAN → write to journal                                [status=executing]
    │
    ▼
LOOP step:
  ├─ guardrails.classify(action) → tier
  ├─ guardrails.allow(tier, contract) → decision
  ├─ allow:    spawn agent → ledger records cost → append journal
  ├─ propose:  write to proposal queue → [status=awaiting_approval]
  │            (resumes when Caleb clicks Approve in web app)
  └─ block:    halt task, page Caleb, log reason
    │
    ▼
CHECKPOINT every N steps:
  - cheap Haiku agent: restate goal, score progress
  - halt on drift | no progress 3× | budget exhausted | turn limit
    │
    ▼
COMPLETE: write deliverable + audit entry              [status=done]
```

### 5.3 Halt conditions (anti-thrash)

| Condition | Trigger | Action |
|---|---|---|
| Budget exhausted | spent ≥ contract.budget.max_usd | halt, log, page Caleb |
| Turn limit | turns ≥ contract.budget.max_turns | halt, log, page Caleb |
| Wallclock limit | elapsed ≥ contract.budget.max_wallclock_s | halt, log, page Caleb |
| No progress | 3 consecutive checkpoints with no advancement | halt, log, page Caleb |
| Goal drift | checkpoint agent returns `drift: true` | halt, log, page Caleb |
| Kill switch | `~/invoker/STOP` exists | halt EVERYTHING, dump state |

### 5.4 Approval surface

When `guardrails.allow()` returns `propose`, the orchestrator writes the proposed action to SQLite `proposals` table with rationale, dry-run output, and estimated cost. Task parks at `status=awaiting_approval`. Web app surfaces pending proposals; Caleb clicks Approve/Deny; daemon resumes the task from the next step.

If approval pending > 24h, the daemon writes a soft reminder into the next morning brief. Does not nag.

**Note on "page Caleb":** throughout this spec, "page Caleb" means *a visible alert banner in the web control centre + an entry in the next morning brief*. No push notifications, no email, no SMS in v0 — those are future surfaces. Severity is conveyed by colour/iconography on the dashboard.

## 6. Anti-failure design

Each named failure mode → structural defence → fallback.

| # | Failure | Component | Mechanism | If defence fails |
|---|---|---|---|---|
| a | Unauthorised side effect | Guardrails + Agent Registry | `allowed_tools` narrowed at spawn + tier-classified tool wrappers reject before side effect fires | Refusal logged in audit; non-critical: task continues; critical: halts |
| b | Silent infinite loop | Orchestrator + Ledger | `max_turns` + `max_wallclock_s` + no-progress checkpoint | Hard halt, web app alert, journal excerpt in next brief |
| c | Context bleed | Orchestrator + Ledger | Fresh SDK session per subagent; per-task `var/tasks/<id>/` workspaces; append-only journals; capability narrows-not-widens | Journals reconstruct who-did-what; bad writes recoverable via journal-as-source-of-truth |
| d | Goal drift | Orchestrator | Separate Haiku checkpoint agent restates goal vs success_criteria every N steps | Halt, "drift detected" entry, Caleb adjudicates in web app |
| e | Cost spiral | Guardrails + Ledger | Per-task budget; parent budget allocated to subagents (sum ≤ parent remaining); daemon-level daily/weekly/monthly caps wrap `messages.create` | Spawning fails closed; orchestrator halts cleanly |
| f | Lost visibility | Ledger + Web app | Live web control centre; SQLite audit; JSONL logs | Kill switch is one `touch` away |
| g | Memory rot | Identity | Hand-edited only; commander proposes via Tier-2; weekly memory-curator agent (v0.1) | Caleb edits directly |

### Two structural rules that hold everything together

1. **No LLM in the safety layer.** Guardrails, Ledger, Queue, Scheduler are pure Python. The only LLM-driven kernel component is the Orchestrator (and its checkpoint helper).
2. **Capability narrows, never widens.** A subagent's contract is always a strict subset of its parent's. Cannot escalate.

### Honest limitations (not solved in v0)

- Caleb mis-approving a Tier-2 proposal. Mitigation: proposals include rationale + dry-run + cost.
- A subtly bad plan that stays within budget and doesn't drift. Mitigation: requires eval/feedback loop, out of scope for v0.
- Anthropic API outage / rate-limit storm. Mitigation: retry with jitter + circuit breaker + degrade gracefully (queue, surface in web app).

## 7. v0 scope

### Component scope

| Component | In v0 | Deferred to v0.1+ |
|---|---|---|
| Identity | `caleb.md` + `invoker.md` files, loaded as context | Commander-proposes-edits flow; identity diff review |
| Memory | identity load; `vault.grep` + `vault.read` tools | Memory-curator agent; auto-memory write-back |
| Agent Registry | file-based defs; SQLite cache; Phase 1 executors registered | Hot-reload on file change; agent versioning |
| Task Queue | SQLite tables; claim/update; parent/child links | Priority field; task interruption |
| Scheduler | cron + file events + HTTP + self-scheduled callbacks | Calendar-event triggers; email-event triggers |
| Orchestrator | plan → loop → checkpoint → halt; **one concurrent top-level task** | Parallel top-level; mid-task replanning |
| Guardrails | tier classifier; `allowed_tools` enforcement; kill switch; daemon-level caps | Per-project caps; time-of-day rules |
| Ledger | audit log; cost tracker (per task + per project); per-task journals | Cost charts; weekly cost report agent; anomaly alerts |

### Web control centre (v0)

URL: `http://127.0.0.1:5577` (served by `invokerd`; bound to `127.0.0.1`, no auth).

- `/` — three columns (Running | Queued | Recent), live-updating via SSE
- Proposal panel: pending Tier-2 with Approve / Deny / View Details
- `/task/<id>` — contract, journal tail, cost-so-far, Kill, Retry
- Cost panel: today / week / month spend, per-project breakdown, budget remaining
- Health: daemon status, last heartbeat, queue depth

Stack: FastAPI + Jinja2 + HTMX + Tailwind. SSE for live state. Single process (no separate frontend build).

### Phase 1 retrofit plan

1. **Move code**: `~/jarvis/` → `~/invoker/`. Existing modules work as-is initially.
2. **Register executors** as agents in `agents/*.md` with tier classifications.
3. **Replace crontab with scheduler triggers**. Keep cron during transition; remove once daemon proves stable.
4. **Migrate `claude -p` calls to `anthropic` SDK** (or Claude Agent SDK where tools are needed). Wire each through Ledger.
5. **Switch proposal UX** from Obsidian Dataview to web app. Existing proposal records keep being written (data); approval surface moves.
6. **Rename vault folder** `_Jarvis` → `_Invoker`.
7. **Remove file locks** — SQLite WAL handles concurrency.

### Effort estimate (rough)

| Slice | Effort |
|---|---|
| Kernel scaffolding (daemon, queue, ledger, guardrails, scheduler) | 3–5 days focused |
| Orchestrator + first agentic task (morning brief) | 2–3 days |
| Web control centre v0 (FastAPI + Jinja + HTMX + Tailwind) | 2–3 days |
| Phase 1 retrofit | 2–3 days |
| Hardening, tests, kill-switch verification | 2 days |
| **Total** | **~2 weeks focused / ~3–4 weeks at evenings pace** |

## 8. Decisions log (forks settled in brainstorm)

| # | Fork | Decision | Reason |
|---|---|---|---|
| 1 | Build path | Kernel-first | Clean architecture; Phase 1 retrofits as first agents |
| 2 | Commander shape | Autonomous daemon | Matches "real-life Jarvis" vision; surfaces independent |
| 3 | Autonomy model | Tiered trust with blast-radius rules | Extends Phase 1's threshold pattern; predictable; auditable |
| 4 | Personal memory | Karpathy wiki + vault as searchable corpus | Matches Anthropic's agentic-search preference; transparent; hand-editable |
| 5 | Project name | Invoker | Describes the kernel's actual function (invokes agents) |
| 6 | Dashboard | Local web app only | Live state, buttons, per-project cost view; replaces Obsidian Dataview approval surface |
| 7 | Concurrency | One top-level for v0, schema supports N | Easier to debug while learning; v0.1 enables via config |
| 8 | Web stack | FastAPI + Jinja2 + HTMX + Tailwind | Single process; no build step; visual ceiling unchanged from React |
| 9 | LLM invocation | Anthropic SDK (one-shots) + Claude Agent SDK (agentic); never `claude -p` from daemon | Avoids subprocess overhead; uniform error handling |
| 10 | DB | SQLite in WAL mode + busy-timeout + retry | Single-user concurrent reads/writes are smooth |
| 11 | Vault dashboard.md | Dropped in favour of web app | Web-app-only choice means vault projection is unnecessary |

## 9. Open questions (need Caleb input before plan)

- **Daemon-level budget caps** — exact daily / weekly / monthly numbers ($). Suggest starting $1 / $5 / $15.
- **Tier-3 spend threshold** — what $ amount makes an action Tier-3? Suggest $0.50/call.
- **Project IDs** — fixed enum, or free-form? Suggest free-form, with a starter list (`invoker-build`, `bbc`, `study`, `jarvis-legacy`).
- **Morning brief schedule** — confirm 06:30 delivery, 06:25 trigger?
- **Anthropic Console account** — separate account/project from any existing? (Recommended for clean billing isolation.)

## 10. References

- MindStudio, *9 Components of an Agentic Operating System*
- Anthropic, *Building Agents with the Claude Agent SDK*
- Existing Jarvis Phase 1 docs in `My Second Brain/Claude Resources/Claude MD Files/Jarvis/`
- Karpathy's LLM-as-personal-knowledge pattern
