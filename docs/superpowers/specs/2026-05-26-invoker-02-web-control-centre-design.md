# Invoker Plan 2 — Web Control Centre v0

**Status:** Design approved 2026-05-26. Ready for implementation planning.
**Predecessor:** [Invoker design spec](./2026-05-26-invoker-design.md) §7 "Web control centre (v0)"; Plan 1 (kernel skeleton) shipped 2026-05-26.
**Successor:** Implementation plan at `~/jarvis/docs/superpowers/plans/2026-05-26-invoker-02-web-control-centre.md` (to be written next).

## 1. Goal

Give Caleb a live, local-only browser view into `invokerd` so he can see what the daemon is doing, audit what it has done, and intervene (Kill, Approve, Deny, Retry, global STOP) without dropping to a shell. The web app is embedded in the daemon — one process, one event loop, shared SQLite pool. No LLM integration yet (Plan 3); the proposal flow is wired end-to-end against seeded fixtures so it's ready the moment Plan 3 produces real proposals.

## 2. Success criteria

1. `http://127.0.0.1:5577/` renders a three-column dashboard matching the visual contract in `~/Documents/stitch-resources/dashboard1/` — Trinity orbs (Scheduler/Ledger/Orchestrator) + active task on the left, Pending Directives in the centre, Health/Cost/Queue on the right.
2. `http://127.0.0.1:5577/task/<id>` renders the task detail view matching `~/Documents/stitch-resources/dashboard2/` — contract, journal tail, agents-used + cost breakdown, Kill/Retry buttons.
3. `http://127.0.0.1:5577/archives` renders a paginated, filterable table of completed/halted/failed tasks.
4. A running task transitioning state (claimed → executing → done) updates all open browser tabs in <1s via SSE, no manual refresh.
5. Approve/Deny on a seeded Tier-2 proposal mutates the DB, writes an event row, and updates every open tab.
6. The global STOP button halts the daemon within ~1.5s (matches Plan 1 SLA) and the browser shows a "Daemon halted" banner.
7. All mutating endpoints reject requests missing or with a stale CSRF token.
8. ~35–40 new tests pass via `uv run pytest`; combined Plan 1 + Plan 2 suite runs in <5s.

## 3. Non-goals

- Multi-user auth, TLS, or any binding beyond `127.0.0.1` (covered by design spec §3).
- Mobile UI (covered by design spec §3); the dashboard is desktop-first.
- Browser-based E2E (Playwright) — deferred to a hardening pass.
- Tailwind local build pipeline — using the CDN per the mockups; locally-built CSS is a polish item.
- Archives or System Health beyond what Plan 2 ships: dedicated `/health` page deferred; `/agents` page deferred.
- Any LLM integration. The proposal panel uses seeded fixtures until Plan 3.

## 4. Architecture

### 4.1 Process model

The web app is mounted inside `invokerd` as an ASGI application. One process, one event loop, one SQLite connection pool shared with the kernel. `daemon.py`'s entrypoint starts the existing scheduler task and a uvicorn server concurrently via `asyncio.gather`; the kill switch (`~/invoker/STOP`) cancels both. Uvicorn is bound to `127.0.0.1:5577`, no auth.

### 4.2 Module layout

```
invoker/
├── kernel/        # unchanged — safety layer stays LLM-free AND web-free
├── db/            # unchanged
├── tools/
├── daemon.py      # extended: also boots the FastAPI app
└── web/           # NEW
    ├── __init__.py
    ├── app.py            # FastAPI app factory, mounts routes & static
    ├── deps.py           # DI: db connection, broker, settings, CSRF
    ├── broker.py         # in-process SSE pub/sub
    ├── queries.py        # read helpers (pure SQL, no kernel state mutation)
    ├── csrf.py           # token issue + verify
    ├── routes/
    │   ├── __init__.py
    │   ├── dashboard.py  # GET /
    │   ├── tasks.py      # GET /task/<id>, POST kill/retry
    │   ├── proposals.py  # POST /proposal/<id>/approve|deny
    │   ├── archives.py   # GET /archives
    │   ├── events.py     # GET /events (SSE)
    │   └── system.py     # POST /system/kill
    ├── templates/
    │   ├── base.html
    │   ├── dashboard.html
    │   ├── task_detail.html
    │   ├── archives.html
    │   └── partials/
    │       ├── active_task.html
    │       ├── trinity_orbs.html
    │       ├── proposal_card.html
    │       ├── proposal_list.html
    │       ├── health_panel.html
    │       ├── cost_panel.html
    │       ├── queue_list.html
    │       ├── task_row.html
    │       └── alert_banner.html
    └── static/
        ├── css/
        └── img/          # exort.jpg, quas.jpg, wex.jpg
```

**Dependency rule:** `invoker/web/` may import from `invoker/kernel/` and `invoker/db/`, but never the reverse. The kernel does not know the web exists. This preserves the design spec §6 invariant: the safety layer is pure Python with no web/LLM coupling.

### 4.3 Live update path

1. Kernel writes a row to the `events` table (existing Plan 1 mechanism).
2. `daemon.py` wires a thin adapter that, after `events.insert()` returns, posts the event onto an in-process `asyncio.Queue` broker. This is the **only** new coupling between kernel and web; it's one line in `daemon.py`, not an import inside `invoker/kernel/`.
3. The SSE endpoint (`GET /events`) calls `broker.subscribe()` and yields `data: {...}\n\n` lines as events arrive.
4. HTMX `sse-swap` directives on partial templates target specific DOM fragments, e.g. `<div sse-swap="task.started" hx-target="#queue-list">`.
5. The DB is the source of truth; the broker is a notification fast-path. Bounded queue (maxsize=128 per subscriber) — slow clients drop events and recover via fragment re-fetch on reconnect.

### 4.4 Action path

Mutating actions are HTMX POSTs that return rendered HTML fragments, not JSON. The handler calls the kernel function directly (in-process, no HTTP loopback), the kernel writes to `events`, the broker fans out to all subscribed browsers, and the originating browser also receives the swapped fragment in the POST response (instant feedback even if SSE is briefly disconnected).

### 4.5 CSRF

`127.0.0.1` binding does not protect against drive-by attacks from other local processes or browser tabs hitting localhost. Every mutating endpoint requires a CSRF token:

- First GET sets `Cookie: invoker_csrf=<token>` (32 random bytes hex-encoded, signed with a per-daemon secret loaded from `var/csrf.key` or auto-generated on first boot).
- POSTs must include both the cookie and a matching `X-CSRF-Token` header (HTMX is configured to forward the cookie value).
- Missing or mismatched → 403 + toast fragment.

## 5. Components

### 5.1 Routes

| Method | Path | Returns | Purpose |
|---|---|---|---|
| GET  | `/` | Full dashboard HTML | 3-column layout |
| GET  | `/task/{id}` | Full task detail HTML | Contract, journal tail (last 200 lines), agents+cost, Kill/Retry |
| GET  | `/archives` | Paginated table HTML | Filter by status, date range, agent. 50/page, cursor-based |
| GET  | `/events` | SSE stream | `task.*`, `proposal.*`, `cost.tick`, `health.tick`, `system.kill` |
| POST | `/task/{id}/kill` | HTMX fragment | `kernel.scheduler.kill_task(id)`; broker → `task.killed` |
| POST | `/task/{id}/retry` | HTMX fragment | `kernel.queue.requeue(id)` |
| POST | `/proposal/{id}/approve` | HTMX fragment | Marks approved; broker → `proposal.resolved` |
| POST | `/proposal/{id}/deny` | HTMX fragment | Marks denied; broker → `proposal.resolved` |
| POST | `/system/kill` | HTMX fragment | Touches `~/invoker/STOP`; daemon halts within ~1s |
| GET  | `/partials/{name}` | HTMX fragment | Re-renders a named partial (`queue`, `cost`, `health`, `active_task`, `trinity`, `proposals`). Used by SSE clients to refresh after they receive a notification |
| GET  | `/static/...` | Static files | CSS, fonts, orb JPGs |

### 5.2 Templates

`base.html` provides: top nav (Dashboard / Task Detail / Archives — "System Health" and other future tabs render greyed-out with a "Plan 3+" tooltip), side nav showing the three kernel layers (Scheduler/Ledger/Orchestrator) with Dota-iconography (Exort/Quas/Wex), alert banner slot, footer, JetBrains Mono + Sora link tags, Tailwind CDN, HTMX + HTMX-SSE extension scripts, a `<script>` block (~30 lines) for `htmx:responseError` / `htmx:sseError` toast rendering.

Each page template extends base. Partials are the unit swapped by SSE/HTMX — the same partial endpoint serves both the initial render and the live update. No template duplication.

### 5.3 Broker

```python
# invoker/web/broker.py
class EventBroker:
    """In-process pub/sub. One asyncio.Queue per connected SSE client.
    Bounded (maxsize=128); slow clients drop events; reconnect refetches."""

    def publish(self, event: dict) -> None: ...
    async def subscribe(self) -> AsyncIterator[dict]: ...
    def subscriber_count(self) -> int: ...  # surfaced on the health panel
```

Created once at app startup, injected into routes via FastAPI dependency. `daemon.py` references it directly when posting events from the kernel-side adapter.

### 5.4 DB access

`invoker/web/queries.py` holds read helpers — pure SQL against the existing Plan 1 schema, no new tables, no kernel state mutation. Examples: `dashboard_state()`, `task_with_journal(id)`, `archive_page(cursor, filters)`, `cost_breakdown(period)`, `pending_proposals()`. Mutating actions go through kernel functions so guardrails + ledger writes still happen.

### 5.5 Static assets

- `invoker/web/static/img/exort.jpg`, `quas.jpg`, `wex.jpg` — copied from `~/Downloads/`.
- `invoker/web/static/css/` — empty in Plan 2 (Tailwind CDN handles everything). Folder exists for future local build.
- Fonts via Google Fonts CDN: JetBrains Mono + Sora. Space Mono is dropped per typography decision.

### 5.6 Trinity orb metrics

Each orb is decorative AND grounded in a real kernel-layer signal, updated via SSE:

| Orb | Layer | Metric | Source |
|---|---|---|---|
| Exort (Fire) | Scheduler | Events emitted per minute (5-minute trailing window) | `events` table count |
| Quas (Ice) | Ledger | Cost rows recorded in the last hour | `costs` table count |
| Wex (Storm) | Orchestrator | Active task progress % (or 0 if idle) | `tasks` row of currently-claimed task |

Each orb's glow intensity scales with its metric; tooltip on hover shows the exact value.

### 5.7 Visual contract

The mockups at `~/Documents/stitch-resources/dashboard1/` (dashboard) and `dashboard2/` (task detail) are the visual reference. Text content changes freely (e.g. "Synthesize Q3 Report" → real task subjects from the DB). Layout, colours, glass/ghost-border treatment, segmented progress bars, animated heartbeat dot, and orb placement are the visual contract. The mockup's "ARCANE_OS//" wordmark becomes "INVOKER//" but the typographic treatment is preserved.

## 6. Data flow

### 6.1 Initial page load (`GET /`)

1. Browser → FastAPI route.
2. `queries.dashboard_state()` runs ~5 small SELECTs (running task, queued tasks, recent events, today's cost by agent, pending proposals) inside a single read-only transaction.
3. Jinja2 renders `dashboard.html`.
4. Response sets `Cookie: invoker_csrf=<token>` if not present.
5. HTMX wires SSE on `<body hx-ext="sse" sse-connect="/events">`.

### 6.2 Live update via SSE

```
scheduler.claim_task(id=T)
        │
        ▼
events.insert(type="task.started", task_id=T)
        │
        ▼
daemon.adapter: broker.publish({"type":"task.started","task_id":T,...})
        │
        ├──────────► subscriber 1's queue
        ├──────────► subscriber 2's queue
        └──────────► subscriber N's queue
                          │
                          ▼
                  SSE: data: {...}\n\n
                          │
                          ▼
       <div sse-swap="task.started" hx-target="#queue-list" hx-get="/partials/queue">
                          │
                          ▼
                  HTMX fetches the fresh partial, swaps it in
```

Partials that need data the SSE payload doesn't carry trigger an `hx-get` of a dedicated fragment endpoint. Partials that can be fully expressed in the event payload swap inline via `sse-swap` + `data-*` attributes.

### 6.3 Approve a proposal

1. HTMX button POSTs `/proposal/{id}/approve` with cookie + `X-CSRF-Token`.
2. Dependency `verify_csrf` compares them; 403 on mismatch.
3. Handler calls `kernel.proposals.approve(id, actor="caleb")` which: (a) writes event row `proposal.approved`, (b) updates proposal row `status`/`resolved_at`.
4. Broker publishes; all browsers update.
5. Handler returns `proposal_card.html` partial with approved state — originating browser swaps instantly; others swap via SSE.

### 6.4 Kill a task

1. POST `/task/{id}/kill` (CSRF-protected).
2. Handler calls `kernel.scheduler.kill_task(id)`, which sets a cooperative cancel flag on the orchestrator's task handle.
3. The orchestrator observes the flag at its next checkpoint. In Plan 2 the only handler is `noop_demo`, which checks between sleeps — kills are effectively instant. Plan 3's real orchestrator inherits the same contract.
4. Kernel writes `task.killed` event; broker fans out.

### 6.5 Global STOP

1. Confirmation modal → POST `/system/kill` (CSRF-protected).
2. Handler writes `~/invoker/STOP`.
3. Handler publishes `system.kill` SSE event.
4. Daemon's existing kill-switch watcher trips within ~1s; `asyncio.gather` cancels both scheduler and uvicorn.
5. Browser sees SSE drop; `htmx:sseError` handler renders "Daemon halted" banner.

### 6.6 Archives

Cursor-based pagination over the `tasks` table. Filter form uses `hx-get="/archives" hx-trigger="change delay:200ms"` — each filter change partial-swaps the table body only, not the full page.

## 7. Error handling

### 7.1 Surface model

Errors return HTTP 4xx/5xx with a small HTML fragment that HTMX swaps into a fixed `#toast-host` div on `htmx:responseError`. No JSON envelopes — the response is the UI.

### 7.2 Catalogue

| Scenario | Status | Surface |
|---|---|---|
| Action targets non-existent ID | 404 | Toast: "Task no longer exists" |
| CSRF token missing/invalid | 403 | Toast: "Session stale — refresh the page" |
| Kernel raises (e.g. `KillSwitchActive`) | 409 | Toast with the kernel's message; HTMX skips the swap |
| Proposal already resolved by another tab | 409 | Toast: "Already resolved"; broker still fires `proposal.resolved` to sync |
| SSE stream errors mid-flight | — | Yield `data: {"type":"error",...}`, then close; HTMX reconnects |
| DB locked / busy_timeout exceeded | 503 | Toast: "Database busy, try again"; user-driven retry |
| Unexpected exception | 500 | Generic toast; full traceback to `var/invoker.log`; no internals leaked |

### 7.3 Principles

- **No silent failures.** Every catch logs to the structured logger. Failed Tier-0/Tier-1 actions go to `events` as `action.failed` so they appear in the audit log.
- **No retries in the web layer.** SQLite WAL + `busy_timeout=5000ms` handles concurrency at the kernel boundary. Web surfaces errors and lets the user decide.
- **Browser-side toast handler** is ~30 lines of vanilla JS in `base.html`, no framework dependency.

## 8. Testing

### 8.1 Layered, fast, no browser

1. **Unit tests for `queries.py`** (~10 tests) — read helpers tested against seeded in-memory SQLite. Pure functions.
2. **Route tests via `httpx.AsyncClient` + ASGI transport** (~15 tests) — for each route: assert HTTP status, assert key DOM strings present (e.g. `"Pending Directives"`, task IDs, cost figures). Renders real templates so Jinja2 syntax errors blow up at test time.
3. **Action integration tests** (~8 tests) — POST Approve/Deny/Kill/Retry; assert (a) HTTP fragment correctness, (b) kernel state change in DB, (c) event row written, (d) broker received the event.
4. **SSE smoke test** (~1 test) — open `/events`, trigger an action from a background task, assert event arrives <1s. Proves wiring end-to-end.
5. **CSRF tests** (~3 tests) — POST without token → 403; POST with stale token → 403; GET sets cookie.
6. **Kill-switch test** (~1 test, extends Plan 1's) — POST `/system/kill`, assert `~/invoker/STOP` exists, assert daemon halts within 1.5s.

### 8.2 Out of scope

- Playwright/browser E2E — deferred to a Plan 5+ hardening pass.
- Visual regression / screenshot diffs — manual eyeballing against the Stitch mockups for v0.
- Load testing — single user, localhost; not realistic until Plan 3 puts real load on it.

### 8.3 Layout

Tests live under `tests/web/` matching the kernel test layout. Combined Plan 1 + Plan 2 suite target: <5s on a modern laptop.

## 9. Seed fixtures (for the proposal flow)

A new fixture script `invoker/web/fixtures.py` (or a CLI subcommand `uv run invokerd seed`) inserts ~5 synthetic Tier-2 proposal rows covering:

- Calendar event creation (low cost, source: email thread)
- Email send (medium cost, source: scheduled task)
- API call to external service (low cost, source: user capture)
- Database cleanup script (high cost, source: cron)
- Identity file edit proposal (medium cost, source: agent insight)

These are wiped+reseeded on demand (`uv run invokerd seed --reset`), never auto-loaded in production. Tests use their own fixtures via pytest, not this script.

## 10. Effort estimate

| Slice | Effort |
|---|---|
| Module scaffolding + daemon embed + Tailwind/HTMX baseline | 0.5 day |
| Base template + nav + side nav + alert banner + toast | 0.5 day |
| Dashboard route + 3 columns + Trinity + active task + queue/cost/health partials | 1 day |
| Task detail route + journal tail + agents/cost breakdown + Kill/Retry | 0.5 day |
| Archives route + cursor pagination + filter form | 0.5 day |
| Broker + SSE endpoint + HTMX wiring on partials | 0.5 day |
| Proposal panel + Approve/Deny endpoints + seed fixtures | 0.5 day |
| Global STOP + CSRF + error toasts | 0.5 day |
| Tests | 0.5 day |
| Polish pass against mockups | 0.5 day |
| **Total** | **~5 days / ~2.5 days focused** |

## 11. Risks

| Risk | Mitigation |
|---|---|
| Broker memory growth if a subscriber stalls | Bounded queues (128 events); drop oldest; subscriber recovers via fragment refetch on reconnect |
| Tailwind CDN unavailable offline | v0 accepts this; local build is a polish item if it becomes friction |
| Embedding uvicorn changes daemon shutdown semantics | Existing kill-switch test extended to cover; `asyncio.gather` cancellation already verified in Plan 1 |
| Jinja2 template error breaks the whole page | Route tests render real templates; CI catches it before commit |
| CSRF cookie lost on daemon restart | Persist secret to `var/csrf.key`; cookies survive restart |

## 12. Decisions log

| # | Fork | Decision | Reason |
|---|---|---|---|
| 1 | Process model | Embedded in `invokerd` | Matches design spec §7; one process to operate |
| 2 | Live updates | SSE | Matches design spec §7; HTMX has first-class SSE support |
| 3 | Typography | JetBrains Mono + Sora headings (drop Space Mono) | User preference; two-font system is cleaner than three |
| 4 | Trinity orbs | Map to Scheduler / Ledger / Orchestrator | Diagnostic AND thematic; reuses Dota Invoker lore (Exort/Quas/Wex) |
| 5 | Proposal flow scope | Full UI + endpoints + seeded fixtures | Ready for Plan 3's real proposals; no rework later |
| 6 | Scope | Lean core + Archives | Validates SSE+HTMX on a non-realtime view; defers thinly-justified pages |
| 7 | Action responses | HTML fragments, not JSON | HTMX-native; the response IS the UI |
| 8 | CSRF | Required on every mutating endpoint | `127.0.0.1` doesn't protect against local drive-by; cheap to add |
| 9 | Errors | Toast fragments, no retries | Surfaces the kernel's reality; user decides |
| 10 | Visual contract | Stitch mockups in `~/Documents/stitch-resources/` | Already designed and approved |
