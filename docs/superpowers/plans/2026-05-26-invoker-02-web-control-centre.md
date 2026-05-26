# Invoker Plan 2 — Web Control Centre v0

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a local FastAPI dashboard embedded inside `invokerd` at `http://127.0.0.1:5577` that gives Caleb a live, three-column view of running/queued/recent tasks, a Pending Directives proposal panel with seeded fixtures, a task detail page with journal tail, an Archives table, and a global STOP button — all driven by HTMX + SSE against the existing Plan 1 kernel.

**Architecture:** New package `invoker/web/` mounted into the existing `invokerd` daemon as an ASGI application. One process, one event loop, shared SQLite pool. Live updates flow `kernel.ledger.audit() → in-process broker → SSE → HTMX fragment refresh via /partials/{name}`. Kernel may not import web; web wraps kernel writes through existing functions so guardrails + ledger still record everything. CSRF protects every mutating endpoint.

**Tech Stack:** Python 3.12, `uv` (env + deps), `FastAPI` + `uvicorn[standard]` (ASGI), `Jinja2` (templates), `sse-starlette` (SSE response helper), `itsdangerous` (CSRF token signing), `HTMX` + `htmx-ext-sse` (via CDN), `Tailwind CSS` (via CDN), `httpx` (test client). Existing Plan 1 deps unchanged.

**Definition of Done (Plan 2):**
1. `uv run invokerd` boots and serves `http://127.0.0.1:5577/` — the three-column dashboard renders against the live SQLite DB.
2. `http://127.0.0.1:5577/task/<id>` renders a task with its contract, journal tail (last 200 lines), agents-used + cost breakdown, and working Kill/Retry buttons.
3. `http://127.0.0.1:5577/archives` renders a paginated, filterable table of `done`/`halted`/`failed` tasks.
4. `uv run invokerd seed` inserts ~5 synthetic Tier-2 proposals; the Pending Directives panel shows them; Approve and Deny mutate the DB and update all open browser tabs via SSE within 1s.
5. Touching `/system/kill` from the browser writes `~/invoker/STOP`; the existing Plan 1 kill switch trips; the daemon halts within 1.5s.
6. Every mutating endpoint rejects requests without a valid CSRF token (403).
7. `uv run pytest` is green across all Plan 1 + Plan 2 tests; combined suite runs in <5s.
8. The dashboard layout, colours, glass/ghost-border treatment, and Trinity orb placement visually match the mockups at `~/Documents/stitch-resources/dashboard1/screen.png` and `dashboard2/screen.png`.

**Out of scope (deferred):**
- Real LLM-driven proposals — Plan 3.
- Tailwind local build pipeline — Plan 5+ polish.
- Dedicated `/health` page or `/agents` page — deferred; their stub nav links render greyed-out.
- Browser-based E2E (Playwright) — deferred to a hardening pass.
- Multi-user auth, TLS, non-loopback binding — out of scope per design spec §3.

**Decisions locked in (from design spec):**
- Typography: JetBrains Mono (body/data) + Sora (headings). Space Mono dropped.
- Trinity orbs map to kernel layers: Exort/Fire → Scheduler (events/min), Quas/Ice → Ledger (cost rows/hr), Wex/Storm → Orchestrator (current task progress %).
- Live updates: SSE with HTMX `sse-swap` triggering `hx-get="/partials/{name}"` so the server always renders from current DB state (payload-free pattern).
- CSRF: per-daemon HMAC-signed token via `itsdangerous`, secret persisted at `var/csrf.key`.
- Process model: web embedded in `invokerd` via `asyncio.TaskGroup`; uvicorn cancelled when the existing `stop` event fires.

---

## File Structure

Plan 2 adds the following under `/home/caleb/invoker/`:

```
invoker/
├── daemon.py                         # MODIFIED: boot uvicorn + register broker listener
├── kernel/
│   └── ledger.py                     # MODIFIED: add subscribe()/listener dispatch in audit()
└── web/                              # NEW
    ├── __init__.py
    ├── app.py                        # FastAPI factory: create_app(broker)
    ├── deps.py                       # FastAPI DI: db, broker, csrf, templates
    ├── broker.py                     # In-process pub/sub (bounded per-subscriber queues)
    ├── queries.py                    # Read helpers (pure SQL, no kernel state mutation)
    ├── csrf.py                       # itsdangerous-backed token issue + verify
    ├── fixtures.py                   # Seed synthetic Tier-2 proposals
    ├── routes/
    │   ├── __init__.py
    │   ├── dashboard.py              # GET /
    │   ├── tasks.py                  # GET /task/{id}, POST /task/{id}/kill|retry
    │   ├── proposals.py              # POST /proposal/{id}/approve|deny
    │   ├── archives.py               # GET /archives
    │   ├── events.py                 # GET /events (SSE)
    │   ├── partials.py               # GET /partials/{name}
    │   └── system.py                 # POST /system/kill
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
    │       ├── recent_list.html
    │       ├── task_row.html
    │       ├── alert_banner.html
    │       └── toast.html
    └── static/
        ├── css/
        │   └── invoker.css           # palette + glass/ghost styles extracted from mockups
        ├── js/
        │   └── invoker.js            # HTMX CSRF header + toast handler (~50 lines)
        └── img/
            ├── exort.jpg             # copied from ~/Downloads/
            ├── quas.jpg
            └── wex.jpg

tests/web/                            # NEW
├── __init__.py
├── conftest.py                       # web-app fixture (booted with seeded DB)
├── test_broker.py
├── test_csrf.py
├── test_queries.py
├── test_dashboard.py
├── test_task_detail.py
├── test_task_actions.py
├── test_proposals.py
├── test_archives.py
├── test_sse.py
├── test_partials.py
├── test_system_kill.py
└── test_daemon_integration.py        # full boot + HTTP + STOP test
```

**Modified files:** `pyproject.toml` (new deps), `invoker/daemon.py` (boot uvicorn + register listener), `invoker/kernel/ledger.py` (add `subscribe()` + dispatch in `audit()`), `README.md` (Plan 2 quickstart note), `CLAUDE.md` (note the web port).

**Dependency rule:** `invoker/web/*` may import from `invoker/kernel/*` and `invoker/db/*`. The reverse is forbidden — `invoker/kernel/*` has zero `import invoker.web` lines. The broker is a plain `asyncio.Queue` registered as a listener; the kernel sees only a `Callable[[dict], Awaitable[None]]` signature.

---

## Task 1: Add web dependencies

**Files:**
- Modify: `/home/caleb/invoker/pyproject.toml`

- [ ] **Step 1: Inspect current deps**

Run:

```bash
cat /home/caleb/invoker/pyproject.toml
```

Expected: shows existing deps (`aiosqlite`, `pydantic`, `python-frontmatter`, `aiofiles`) and dev deps (`pytest`, `pytest-asyncio`, `anyio`, `ruff`).

- [ ] **Step 2: Add Plan 2 deps**

Edit `/home/caleb/invoker/pyproject.toml`, replacing the `dependencies` and `[project.optional-dependencies]` blocks:

```toml
dependencies = [
    "aiosqlite>=0.20.0",
    "pydantic>=2.8.0",
    "python-frontmatter>=1.1.0",
    "aiofiles>=24.1.0",
    "fastapi>=0.115.0",
    "uvicorn[standard]>=0.32.0",
    "jinja2>=3.1.4",
    "sse-starlette>=2.1.3",
    "itsdangerous>=2.2.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.3.0",
    "pytest-asyncio>=0.24.0",
    "anyio>=4.6.0",
    "ruff>=0.7.0",
    "httpx>=0.27.0",
]
```

- [ ] **Step 3: Sync deps**

Run:

```bash
cd /home/caleb/invoker && uv sync --extra dev
```

Expected: installs the new packages; updates `uv.lock`. No errors.

- [ ] **Step 4: Verify imports**

Run:

```bash
cd /home/caleb/invoker && uv run python -c "import fastapi, uvicorn, jinja2, itsdangerous, sse_starlette, httpx; print('ok')"
```

Expected: prints `ok`.

- [ ] **Step 5: Commit**

```bash
cd /home/caleb/invoker
git add pyproject.toml uv.lock
git commit -m "chore(deps): add FastAPI/uvicorn/Jinja2/SSE/CSRF/httpx for Plan 2"
```

---

## Task 2: Web package skeleton

**Files:**
- Create: `/home/caleb/invoker/invoker/web/__init__.py`
- Create: `/home/caleb/invoker/invoker/web/routes/__init__.py`
- Create: `/home/caleb/invoker/invoker/web/templates/.gitkeep`
- Create: `/home/caleb/invoker/invoker/web/templates/partials/.gitkeep`
- Create: `/home/caleb/invoker/invoker/web/static/css/.gitkeep`
- Create: `/home/caleb/invoker/invoker/web/static/js/.gitkeep`
- Create: `/home/caleb/invoker/invoker/web/static/img/.gitkeep`
- Create: `/home/caleb/invoker/tests/web/__init__.py`

- [ ] **Step 1: Create directory tree**

Run:

```bash
mkdir -p /home/caleb/invoker/invoker/web/{routes,templates/partials,static/css,static/js,static/img}
mkdir -p /home/caleb/invoker/tests/web
```

- [ ] **Step 2: Create empty package files**

Create `/home/caleb/invoker/invoker/web/__init__.py`:

```python
"""Web control centre — embedded FastAPI app served by invokerd.

See ~/jarvis/docs/superpowers/specs/2026-05-26-invoker-02-web-control-centre-design.md
"""
```

Create `/home/caleb/invoker/invoker/web/routes/__init__.py`:

```python
"""HTTP route modules. One file per route group."""
```

Create `/home/caleb/invoker/tests/web/__init__.py` (empty file):

```bash
touch /home/caleb/invoker/tests/web/__init__.py
```

Create the `.gitkeep` files so empty dirs are tracked:

```bash
touch /home/caleb/invoker/invoker/web/templates/.gitkeep
touch /home/caleb/invoker/invoker/web/templates/partials/.gitkeep
touch /home/caleb/invoker/invoker/web/static/css/.gitkeep
touch /home/caleb/invoker/invoker/web/static/js/.gitkeep
touch /home/caleb/invoker/invoker/web/static/img/.gitkeep
```

- [ ] **Step 3: Verify the package imports**

Run:

```bash
cd /home/caleb/invoker && uv run python -c "import invoker.web; import invoker.web.routes; print('ok')"
```

Expected: prints `ok`.

- [ ] **Step 4: Commit**

```bash
cd /home/caleb/invoker
git add invoker/web tests/web
git commit -m "feat(web): scaffold invoker/web package + tests/web tree"
```

---

## Task 3: Event broker (in-process pub/sub)

**Files:**
- Create: `/home/caleb/invoker/invoker/web/broker.py`
- Create: `/home/caleb/invoker/tests/web/test_broker.py`

- [ ] **Step 1: Write the failing test**

Create `/home/caleb/invoker/tests/web/test_broker.py`:

```python
"""EventBroker: in-process pub/sub for SSE clients."""

from __future__ import annotations

import asyncio

import pytest

from invoker.web.broker import EventBroker


async def test_subscribe_receives_published_event() -> None:
    broker = EventBroker()
    received: list[dict] = []

    async def consume() -> None:
        async for ev in broker.subscribe():
            received.append(ev)
            if len(received) == 2:
                return

    consumer = asyncio.create_task(consume())
    await asyncio.sleep(0.01)  # let subscribe() register

    await broker.publish({"type": "task.started", "task_id": "t1"})
    await broker.publish({"type": "task.done", "task_id": "t1"})

    await asyncio.wait_for(consumer, timeout=1.0)
    assert received == [
        {"type": "task.started", "task_id": "t1"},
        {"type": "task.done", "task_id": "t1"},
    ]


async def test_subscriber_count_reflects_active_consumers() -> None:
    broker = EventBroker()
    assert broker.subscriber_count() == 0

    async def consume() -> None:
        async for _ in broker.subscribe():
            pass

    c1 = asyncio.create_task(consume())
    c2 = asyncio.create_task(consume())
    await asyncio.sleep(0.01)
    assert broker.subscriber_count() == 2

    c1.cancel()
    c2.cancel()
    with pytest.raises(asyncio.CancelledError):
        await c1
    with pytest.raises(asyncio.CancelledError):
        await c2
    await asyncio.sleep(0.01)
    assert broker.subscriber_count() == 0


async def test_slow_subscriber_drops_oldest_events() -> None:
    """Bounded queue: when full, drop oldest and keep going. No backpressure on publisher."""
    broker = EventBroker(maxsize=4)

    # Subscribe but don't consume yet.
    async def consume(received: list[dict]) -> None:
        async for ev in broker.subscribe():
            received.append(ev)
            if len(received) >= 4:
                return

    received: list[dict] = []
    consumer = asyncio.create_task(consume(received))
    await asyncio.sleep(0.01)

    # Publish 8 events while consumer is asleep.
    for i in range(8):
        await broker.publish({"type": "task.tick", "n": i})

    await asyncio.wait_for(consumer, timeout=1.0)
    # Latest 4 survived; oldest 4 dropped.
    assert [e["n"] for e in received] == [4, 5, 6, 7]
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_broker.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'invoker.web.broker'`.

- [ ] **Step 3: Implement the broker**

Create `/home/caleb/invoker/invoker/web/broker.py`:

```python
"""In-process pub/sub for SSE clients.

One asyncio.Queue per connected subscriber. Bounded — slow clients drop
oldest events; reconnect re-fetches via /partials/{name} from the DB
(source of truth).
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator


class EventBroker:
    """Fan out kernel events to all live SSE subscribers.

    Public API:
      - publish(event):   called from the daemon's ledger-listener adapter
      - subscribe():      async iterator used by the /events SSE handler
      - subscriber_count(): exposed on the health panel
    """

    def __init__(self, maxsize: int = 128) -> None:
        self._maxsize = maxsize
        self._subscribers: set[asyncio.Queue[dict]] = set()

    def subscriber_count(self) -> int:
        return len(self._subscribers)

    async def publish(self, event: dict) -> None:
        """Best-effort fanout. Slow subscribers drop oldest events."""
        for q in list(self._subscribers):
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                # Drop oldest, then enqueue the new one.
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
                try:
                    q.put_nowait(event)
                except asyncio.QueueFull:
                    pass  # subscriber is gone

    async def subscribe(self) -> AsyncIterator[dict]:
        q: asyncio.Queue[dict] = asyncio.Queue(maxsize=self._maxsize)
        self._subscribers.add(q)
        try:
            while True:
                yield await q.get()
        finally:
            self._subscribers.discard(q)
```

- [ ] **Step 4: Run test to verify it passes**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_broker.py -v
```

Expected: 3 PASSED.

- [ ] **Step 5: Commit**

```bash
cd /home/caleb/invoker
git add invoker/web/broker.py tests/web/test_broker.py
git commit -m "feat(web): in-process EventBroker for SSE fanout"
```

---

## Task 4: Ledger listener hook (kernel → broker bridge)

**Files:**
- Modify: `/home/caleb/invoker/invoker/kernel/ledger.py`
- Create: `/home/caleb/invoker/tests/kernel/test_ledger_listeners.py`

- [ ] **Step 1: Write the failing test**

Create `/home/caleb/invoker/tests/kernel/test_ledger_listeners.py`:

```python
"""Ledger listener API — daemon registers broker.publish here."""

from __future__ import annotations

from pathlib import Path

from invoker.db.migrations import apply_schema
from invoker.kernel import ledger


from invoker.kernel.contract import Budget, Contract
from invoker.kernel.queue import enqueue


def _contract(id_: str = "t1") -> Contract:
    return Contract(
        id=id_,
        parent_id=None,
        project_id="invoker-build",
        goal=f"goal {id_}",
        success_criteria=[],
        tier_ceiling=2,
        budget=Budget(max_usd=1.0, max_turns=3, max_wallclock_s=60),
        allowed_tools=[],
        handler="noop",
    )


async def test_audit_invokes_registered_listener(invoker_root: Path) -> None:
    await apply_schema()
    (invoker_root / "etc" / "budgets.toml").write_text(
        "[caps]\n[rate_limits]\n[pricing]\n", encoding="utf-8"
    )
    ledger.reload()
    # events.task_id has a FK on tasks(id) — seed the row first.
    await enqueue(_contract("t1"))

    received: list[dict] = []

    async def listener(event: dict) -> None:
        received.append(event)

    ledger.subscribe(listener)
    try:
        await ledger.audit("test.event", task_id="t1", payload={"k": "v"})
        assert received == [
            {"event_type": "test.event", "task_id": "t1", "payload": {"k": "v"}}
        ]
    finally:
        ledger.unsubscribe(listener)


async def test_listener_exception_does_not_break_audit(invoker_root: Path) -> None:
    """A failing listener must not stop the audit row from being written."""
    await apply_schema()
    (invoker_root / "etc" / "budgets.toml").write_text(
        "[caps]\n[rate_limits]\n[pricing]\n", encoding="utf-8"
    )
    ledger.reload()
    await enqueue(_contract("t1"))

    async def boom(event: dict) -> None:
        raise RuntimeError("listener exploded")

    ledger.subscribe(boom)
    try:
        await ledger.audit("test.event", task_id="t1", payload={})
    finally:
        ledger.unsubscribe(boom)

    # Confirm the row was still inserted.
    from invoker.db.connection import get_db

    async with get_db() as db:
        async with db.execute(
            "SELECT event_type FROM events WHERE task_id=?", ("t1",)
        ) as cur:
            row = await cur.fetchone()
    assert row is not None and row[0] == "test.event"
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/kernel/test_ledger_listeners.py -v
```

Expected: FAIL — `AttributeError: module 'invoker.kernel.ledger' has no attribute 'subscribe'`.

- [ ] **Step 3: Add the listener API to ledger.py**

Edit `/home/caleb/invoker/invoker/kernel/ledger.py`. Add these module-level additions (near the top, after the existing module-level cache vars):

```python
from collections.abc import Awaitable, Callable

Listener = Callable[[dict], Awaitable[None]]
_LISTENERS: list[Listener] = []


def subscribe(listener: Listener) -> None:
    """Register a coroutine that will be called with every audited event.

    The dict passed to the listener has keys: event_type, task_id, payload.
    Used by daemon.py to wire the kernel audit log into the web broker.
    """
    if listener not in _LISTENERS:
        _LISTENERS.append(listener)


def unsubscribe(listener: Listener) -> None:
    if listener in _LISTENERS:
        _LISTENERS.remove(listener)


async def _dispatch_listeners(event_type: str, task_id: str | None, payload: dict) -> None:
    """Best-effort fanout. Listener failures must not affect kernel callers."""
    for fn in list(_LISTENERS):
        try:
            await fn({"event_type": event_type, "task_id": task_id, "payload": payload})
        except Exception as exc:  # noqa: BLE001
            import logging

            logging.getLogger("invoker.ledger").warning(
                "listener %r raised %r", fn, exc
            )
```

Then modify the existing `audit()` function so that after the DB write it dispatches to listeners. Replace the existing `audit()` function body with:

```python
async def audit(
    event_type: str, *, task_id: str | None = None, payload: dict | None = None
) -> None:
    """Append an event to the audit log, then notify any registered listeners."""
    payload = payload or {}
    async with get_db() as db:
        await db.execute(
            "INSERT INTO events (task_id, event_type, payload_json, created_at) "
            "VALUES (?, ?, ?, ?)",
            (task_id, event_type, json.dumps(payload), int(time.time())),
        )
        await db.commit()
    await _dispatch_listeners(event_type, task_id, payload)
```

- [ ] **Step 4: Run test to verify it passes**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/kernel/test_ledger_listeners.py -v
```

Expected: 2 PASSED.

- [ ] **Step 5: Verify Plan 1 ledger tests still pass**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/kernel/test_ledger.py -v
```

Expected: all existing ledger tests still PASS — listeners only run if registered.

- [ ] **Step 6: Commit**

```bash
cd /home/caleb/invoker
git add invoker/kernel/ledger.py tests/kernel/test_ledger_listeners.py
git commit -m "feat(ledger): add subscribe/unsubscribe listener hook for web broker"
```

---

## Task 5: CSRF token issue + verify

**Files:**
- Create: `/home/caleb/invoker/invoker/web/csrf.py`
- Create: `/home/caleb/invoker/tests/web/test_csrf.py`

- [ ] **Step 1: Write the failing test**

Create `/home/caleb/invoker/tests/web/test_csrf.py`:

```python
"""CSRF token issue + verify (HMAC-signed via itsdangerous)."""

from __future__ import annotations

from pathlib import Path

import pytest

from invoker.web import csrf


def test_issue_returns_url_safe_token(invoker_root: Path) -> None:
    token = csrf.issue()
    assert isinstance(token, str)
    assert len(token) > 20
    # url-safe: no whitespace, no '+/' (itsdangerous uses urlsafe_b64)
    assert " " not in token


def test_verify_accepts_recent_token(invoker_root: Path) -> None:
    token = csrf.issue()
    assert csrf.verify(token) is True


def test_verify_rejects_garbage(invoker_root: Path) -> None:
    assert csrf.verify("not-a-real-token") is False
    assert csrf.verify("") is False


def test_verify_rejects_token_from_different_secret(invoker_root: Path, tmp_path: Path) -> None:
    """If a different secret is used, the token must not verify."""
    token = csrf.issue()
    # Rotate the on-disk secret and reload.
    (invoker_root / "var" / "csrf.key").unlink()
    csrf.reload()
    new_token = csrf.issue()
    assert csrf.verify(token) is False  # signed with old secret
    assert csrf.verify(new_token) is True


def test_secret_persisted_across_reloads(invoker_root: Path) -> None:
    """The secret file must survive a reload so cookies stay valid."""
    csrf.reload()
    token = csrf.issue()
    csrf.reload()  # simulate a daemon restart
    assert csrf.verify(token) is True
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_csrf.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'invoker.web.csrf'`.

- [ ] **Step 3: Implement CSRF**

Create `/home/caleb/invoker/invoker/web/csrf.py`:

```python
"""CSRF tokens — HMAC-signed via itsdangerous.

The secret is persisted at var/csrf.key so cookies survive a daemon restart.
Created on first use; permissions 0600. Tokens are stateless — the server
verifies the signature, no DB lookup.
"""

from __future__ import annotations

import secrets

from itsdangerous import BadSignature, URLSafeTimedSerializer

from invoker import config as _config

# Tokens are valid for 30 days. Long enough to survive a workday + sleep.
MAX_AGE_S = 60 * 60 * 24 * 30

_SERIALIZER: URLSafeTimedSerializer | None = None


def _secret_path():
    return _config.INVOKER_ROOT / "var" / "csrf.key"


def _load_or_create_secret() -> bytes:
    path = _secret_path()
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        secret = secrets.token_bytes(32)
        path.write_bytes(secret)
        path.chmod(0o600)
        return secret
    return path.read_bytes()


def reload() -> None:
    """Re-read the on-disk secret. Called at daemon startup."""
    global _SERIALIZER
    secret = _load_or_create_secret()
    _SERIALIZER = URLSafeTimedSerializer(secret, salt="invoker-csrf")


def _ser() -> URLSafeTimedSerializer:
    if _SERIALIZER is None:
        reload()
    assert _SERIALIZER is not None
    return _SERIALIZER


def issue() -> str:
    """Issue a fresh signed token. Embedded as both Cookie and X-CSRF-Token."""
    nonce = secrets.token_urlsafe(16)
    return _ser().dumps(nonce)


def verify(token: str) -> bool:
    """True if token is a valid, non-expired CSRF token."""
    if not token:
        return False
    try:
        _ser().loads(token, max_age=MAX_AGE_S)
        return True
    except BadSignature:
        return False
    except Exception:  # noqa: BLE001
        return False
```

- [ ] **Step 4: Run test to verify it passes**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_csrf.py -v
```

Expected: 5 PASSED.

- [ ] **Step 5: Commit**

```bash
cd /home/caleb/invoker
git add invoker/web/csrf.py tests/web/test_csrf.py
git commit -m "feat(web): CSRF tokens with persisted HMAC secret"
```

---

## Task 6: DB read helpers (queries.py)

**Files:**
- Create: `/home/caleb/invoker/invoker/web/queries.py`
- Create: `/home/caleb/invoker/tests/web/test_queries.py`

- [ ] **Step 1: Write the failing test**

Create `/home/caleb/invoker/tests/web/test_queries.py`:

```python
"""Web read-helpers — pure SQL over Plan 1 schema, no kernel mutation."""

from __future__ import annotations

import json
import time
from pathlib import Path

from invoker.db.connection import get_db
from invoker.db.migrations import apply_schema
from invoker.kernel.contract import Budget, Contract
from invoker.kernel.queue import enqueue, update
from invoker.web import queries


def _c(id_: str = "t1") -> Contract:
    return Contract(
        id=id_,
        parent_id=None,
        project_id="invoker-build",
        goal=f"goal {id_}",
        success_criteria=[],
        tier_ceiling=2,
        budget=Budget(max_usd=1.0, max_turns=3, max_wallclock_s=60),
        allowed_tools=[],
        handler="noop",
    )


async def test_dashboard_state_returns_expected_shape(invoker_root: Path) -> None:
    await apply_schema()
    await enqueue(_c("t1"))
    await enqueue(_c("t2"))

    state = await queries.dashboard_state()
    assert "running" in state
    assert "queued" in state
    assert "recent" in state
    assert "pending_proposals" in state
    assert "cost_today" in state
    assert "health" in state

    assert {t["id"] for t in state["queued"]} >= {"t1", "t2"}


async def test_dashboard_state_shows_running_task(invoker_root: Path) -> None:
    await apply_schema()
    await enqueue(_c("t1"))
    await update("t1", status="executing", claimed_at=int(time.time()))

    state = await queries.dashboard_state()
    assert state["running"] is not None
    assert state["running"]["id"] == "t1"
    assert state["running"]["status"] == "executing"


async def test_task_with_journal_includes_tail(invoker_root: Path) -> None:
    await apply_schema()
    await enqueue(_c("t1"))

    # Seed a journal file directly.
    jdir = invoker_root / "var" / "tasks" / "t1"
    jdir.mkdir(parents=True, exist_ok=True)
    lines = [f"line {i}" for i in range(300)]
    (jdir / "journal.md").write_text("\n".join(lines), encoding="utf-8")

    result = await queries.task_with_journal("t1")
    assert result is not None
    assert result["task"]["id"] == "t1"
    # Tail is the last 200 lines.
    assert len(result["journal_tail"]) == 200
    assert result["journal_tail"][-1] == "line 299"


async def test_archive_page_paginates(invoker_root: Path) -> None:
    await apply_schema()
    for i in range(120):
        await enqueue(_c(f"a{i:03d}"))
        await update(
            f"a{i:03d}", status="done", completed_at=int(time.time()) - (120 - i)
        )

    page1 = await queries.archive_page(cursor=None, limit=50, status=None, agent=None)
    assert len(page1["rows"]) == 50
    assert page1["next_cursor"] is not None

    page2 = await queries.archive_page(
        cursor=page1["next_cursor"], limit=50, status=None, agent=None
    )
    assert len(page2["rows"]) == 50
    # No overlap.
    page1_ids = {r["id"] for r in page1["rows"]}
    page2_ids = {r["id"] for r in page2["rows"]}
    assert page1_ids.isdisjoint(page2_ids)


async def test_pending_proposals_returns_only_pending(invoker_root: Path) -> None:
    await apply_schema()
    await enqueue(_c("t1"))
    now = int(time.time())
    async with get_db() as db:
        await db.execute(
            "INSERT INTO proposals (id, task_id, tool_name, tool_args_json, "
            "rationale, estimated_usd, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("p1", "t1", "calendar.add", json.dumps({}), "why", 0.04, "pending", now),
        )
        await db.execute(
            "INSERT INTO proposals (id, task_id, tool_name, tool_args_json, "
            "rationale, estimated_usd, status, created_at, resolved_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("p2", "t1", "email.send", json.dumps({}), "why", 0.0, "approved", now, now),
        )

    proposals = await queries.pending_proposals()
    assert [p["id"] for p in proposals] == ["p1"]


async def test_cost_breakdown_today(invoker_root: Path) -> None:
    await apply_schema()
    await enqueue(_c("t1"))
    now = int(time.time())
    async with get_db() as db:
        await db.execute(
            "INSERT INTO costs (task_id, agent_name, model, input_tokens, "
            "output_tokens, usd_cost, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("t1", "agent_a", "claude", 100, 200, 1.50, now),
        )
        await db.execute(
            "INSERT INTO costs (task_id, agent_name, model, input_tokens, "
            "output_tokens, usd_cost, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("t1", "agent_b", "claude", 50, 50, 0.50, now),
        )

    breakdown = await queries.cost_breakdown_today()
    assert breakdown["total_usd"] == 2.0
    by_agent = {row["agent_name"]: row["usd_cost"] for row in breakdown["by_agent"]}
    assert by_agent == {"agent_a": 1.5, "agent_b": 0.5}
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_queries.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'invoker.web.queries'`.

- [ ] **Step 3: Implement queries.py**

Create `/home/caleb/invoker/invoker/web/queries.py`:

```python
"""Read helpers for the web layer.

All functions are pure SELECTs against Plan 1's schema. No kernel state
mutation here — actions go through invoker.kernel.* functions.
"""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from typing import Any

from invoker import config as _config
from invoker.db.connection import get_db

_TASK_COLS = (
    "id, parent_id, project_id, goal, status, tier_ceiling, "
    "created_at, claimed_at, completed_at, halt_reason"
)


def _task_row(row: tuple) -> dict[str, Any]:
    return {
        "id": row[0],
        "parent_id": row[1],
        "project_id": row[2],
        "goal": row[3],
        "status": row[4],
        "tier_ceiling": row[5],
        "created_at": row[6],
        "claimed_at": row[7],
        "completed_at": row[8],
        "halt_reason": row[9],
    }


def _day_start_epoch() -> int:
    now = datetime.now(UTC)
    return int(datetime(now.year, now.month, now.day, tzinfo=UTC).timestamp())


async def dashboard_state() -> dict[str, Any]:
    """One-shot fetch for everything the dashboard route renders."""
    async with get_db() as db:
        async with db.execute(
            f"SELECT {_TASK_COLS} FROM tasks WHERE status='executing' "
            f"AND parent_id IS NULL ORDER BY claimed_at DESC LIMIT 1"
        ) as cur:
            row = await cur.fetchone()
        running = _task_row(row) if row else None

        async with db.execute(
            f"SELECT {_TASK_COLS} FROM tasks WHERE status='queued' "
            f"ORDER BY created_at LIMIT 10"
        ) as cur:
            queued = [_task_row(r) for r in await cur.fetchall()]

        async with db.execute(
            f"SELECT {_TASK_COLS} FROM tasks WHERE status IN ('done','halted','failed') "
            f"ORDER BY completed_at DESC LIMIT 10"
        ) as cur:
            recent = [_task_row(r) for r in await cur.fetchall()]

        async with db.execute(
            "SELECT id, task_id, tool_name, tool_args_json, rationale, "
            "estimated_usd, created_at FROM proposals WHERE status='pending' "
            "ORDER BY created_at DESC LIMIT 20"
        ) as cur:
            proposals = [
                {
                    "id": r[0],
                    "task_id": r[1],
                    "tool_name": r[2],
                    "tool_args": json.loads(r[3]),
                    "rationale": r[4],
                    "estimated_usd": r[5],
                    "created_at": r[6],
                }
                for r in await cur.fetchall()
            ]

    cost_today = await cost_breakdown_today()
    health = await health_snapshot()

    return {
        "running": running,
        "queued": queued,
        "recent": recent,
        "pending_proposals": proposals,
        "cost_today": cost_today,
        "health": health,
    }


async def task_with_journal(task_id: str) -> dict[str, Any] | None:
    """Task row + last 200 journal lines + cost rows."""
    async with get_db() as db:
        async with db.execute(
            f"SELECT {_TASK_COLS}, contract_json FROM tasks WHERE id=?", (task_id,)
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            return None
        task = _task_row(row)
        task["contract"] = json.loads(row[10])

        async with db.execute(
            "SELECT agent_name, model, input_tokens, output_tokens, usd_cost "
            "FROM costs WHERE task_id=? ORDER BY created_at",
            (task_id,),
        ) as cur:
            costs = [
                {
                    "agent_name": r[0],
                    "model": r[1],
                    "input_tokens": r[2],
                    "output_tokens": r[3],
                    "usd_cost": r[4],
                }
                for r in await cur.fetchall()
            ]

    # Journal tail (file-based).
    journal_path = _config.TASKS_DIR / task_id / "journal.md"
    journal_tail: list[str] = []
    if journal_path.exists():
        text = journal_path.read_text(encoding="utf-8")
        journal_tail = text.splitlines()[-200:]

    return {
        "task": task,
        "costs": costs,
        "journal_tail": journal_tail,
    }


async def archive_page(
    cursor: int | None,
    limit: int,
    status: str | None,
    agent: str | None,
) -> dict[str, Any]:
    """Cursor-paginated archive table. Cursor = completed_at of last row on prior page."""
    conditions = ["status IN ('done', 'halted', 'failed')"]
    params: list[Any] = []
    if status:
        conditions.append("status = ?")
        params.append(status)
    if agent:
        # Match against the JSON contract — simple LIKE since contract_json is text.
        conditions.append("contract_json LIKE ?")
        params.append(f'%"{agent}"%')
    if cursor is not None:
        conditions.append("completed_at < ?")
        params.append(cursor)
    where = " AND ".join(conditions)

    async with get_db() as db:
        async with db.execute(
            f"SELECT {_TASK_COLS} FROM tasks WHERE {where} "
            f"ORDER BY completed_at DESC LIMIT ?",
            (*params, limit + 1),
        ) as cur:
            rows = [_task_row(r) for r in await cur.fetchall()]

    has_next = len(rows) > limit
    rows = rows[:limit]
    next_cursor = rows[-1]["completed_at"] if has_next and rows else None
    return {"rows": rows, "next_cursor": next_cursor}


async def pending_proposals() -> list[dict[str, Any]]:
    async with get_db() as db:
        async with db.execute(
            "SELECT id, task_id, tool_name, tool_args_json, rationale, "
            "estimated_usd, created_at FROM proposals WHERE status='pending' "
            "ORDER BY created_at DESC"
        ) as cur:
            return [
                {
                    "id": r[0],
                    "task_id": r[1],
                    "tool_name": r[2],
                    "tool_args": json.loads(r[3]),
                    "rationale": r[4],
                    "estimated_usd": r[5],
                    "created_at": r[6],
                }
                for r in await cur.fetchall()
            ]


async def cost_breakdown_today() -> dict[str, Any]:
    day_start = _day_start_epoch()
    async with get_db() as db:
        async with db.execute(
            "SELECT COALESCE(SUM(usd_cost), 0.0) FROM costs WHERE created_at >= ?",
            (day_start,),
        ) as cur:
            total = (await cur.fetchone())[0]
        async with db.execute(
            "SELECT agent_name, COALESCE(SUM(usd_cost), 0.0) FROM costs "
            "WHERE created_at >= ? GROUP BY agent_name ORDER BY 2 DESC",
            (day_start,),
        ) as cur:
            by_agent = [
                {"agent_name": r[0] or "unknown", "usd_cost": float(r[1])}
                for r in await cur.fetchall()
            ]
    return {"total_usd": float(total), "by_agent": by_agent}


async def health_snapshot() -> dict[str, Any]:
    """Daemon health metrics: queue depth, last heartbeat, kill-switch state."""
    now = int(time.time())
    async with get_db() as db:
        async with db.execute(
            "SELECT COUNT(*) FROM tasks WHERE status='queued'"
        ) as cur:
            queue_depth = (await cur.fetchone())[0]
        async with db.execute(
            "SELECT MAX(created_at) FROM events"
        ) as cur:
            last_event_at = (await cur.fetchone())[0]

    stop_present = _config.STOP_FILE.exists()
    return {
        "queue_depth": int(queue_depth),
        "last_event_at": int(last_event_at) if last_event_at else None,
        "last_event_age_s": (now - int(last_event_at)) if last_event_at else None,
        "stop_file_present": stop_present,
        "status": "halted" if stop_present else "running",
    }


async def trinity_metrics() -> dict[str, Any]:
    """Three orb metrics — see spec §5.6."""
    now = int(time.time())
    five_min_ago = now - 300
    hour_ago = now - 3600
    async with get_db() as db:
        async with db.execute(
            "SELECT COUNT(*) FROM events WHERE created_at >= ?", (five_min_ago,)
        ) as cur:
            events_5min = (await cur.fetchone())[0]
        async with db.execute(
            "SELECT COUNT(*) FROM costs WHERE created_at >= ?", (hour_ago,)
        ) as cur:
            cost_rows_hour = (await cur.fetchone())[0]
        async with db.execute(
            "SELECT id, claimed_at FROM tasks WHERE status='executing' "
            "AND parent_id IS NULL ORDER BY claimed_at DESC LIMIT 1"
        ) as cur:
            row = await cur.fetchone()

    # Progress %: scale claimed-duration against max_wallclock_s on the contract,
    # capped at 99% (we never claim "done" mid-flight).
    progress_pct = 0
    if row:
        async with get_db() as db:
            async with db.execute(
                "SELECT contract_json FROM tasks WHERE id=?", (row[0],)
            ) as cur:
                cj = (await cur.fetchone())[0]
        contract = json.loads(cj)
        elapsed = now - (row[1] or now)
        max_s = contract.get("budget", {}).get("max_wallclock_s", 60)
        progress_pct = min(99, int((elapsed / max_s) * 100))

    return {
        "exort_events_per_5min": int(events_5min),
        "quas_cost_rows_per_hour": int(cost_rows_hour),
        "wex_active_progress_pct": progress_pct,
    }
```

- [ ] **Step 4: Run test to verify it passes**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_queries.py -v
```

Expected: 6 PASSED.

- [ ] **Step 5: Commit**

```bash
cd /home/caleb/invoker
git add invoker/web/queries.py tests/web/test_queries.py
git commit -m "feat(web): DB read helpers (dashboard, task detail, archives, cost, health, trinity)"
```

---

## Task 7: Static assets — orb images + CSS + JS

**Files:**
- Copy: `/home/caleb/Downloads/exort.jpg` → `/home/caleb/invoker/invoker/web/static/img/exort.jpg`
- Copy: `/home/caleb/Downloads/quas.jpg` → `/home/caleb/invoker/invoker/web/static/img/quas.jpg`
- Copy: `/home/caleb/Downloads/wex.jpg` → `/home/caleb/invoker/invoker/web/static/img/wex.jpg`
- Create: `/home/caleb/invoker/invoker/web/static/css/invoker.css`
- Create: `/home/caleb/invoker/invoker/web/static/js/invoker.js`

- [ ] **Step 1: Copy the orb images**

Run:

```bash
cp /home/caleb/Downloads/exort.jpg /home/caleb/invoker/invoker/web/static/img/exort.jpg
cp /home/caleb/Downloads/quas.jpg  /home/caleb/invoker/invoker/web/static/img/quas.jpg
cp /home/caleb/Downloads/wex.jpg   /home/caleb/invoker/invoker/web/static/img/wex.jpg
ls -la /home/caleb/invoker/invoker/web/static/img/
```

Expected: three JPG files, each between ~150KB and ~200KB.

- [ ] **Step 2: Write the CSS file**

Create `/home/caleb/invoker/invoker/web/static/css/invoker.css`:

```css
/* Invoker — glass + ghost-border styles extracted from the Stitch mockups.
   Tailwind CDN provides utilities; this file adds non-utility primitives
   that the mockups use (backdrop-filter blur, ghost-border, glow rings,
   segmented progress bars). */

:root {
  --surface: #131318;
  --surface-container: #1f1f25;
  --surface-container-low: #1b1b20;
  --surface-container-high: #2a292f;
  --surface-container-highest: #35343a;
  --surface-container-lowest: #0e0e13;
  --on-surface: #e4e1e9;
  --on-surface-variant: #d4c0d7;
  --outline: #9d8ba0;
  --outline-variant: #504255;
  --primary: #ebb2ff;        /* arcane purple — Wex / Orchestrator */
  --primary-container: #bc00ff;
  --secondary: #a2e7ff;      /* ice blue — Quas / Ledger */
  --tertiary: #ffb59e;       /* fiery orange — Exort / Scheduler */
  --error: #ffb4ab;
  --error-container: #93000a;
  --void: #0a0a0f;
}

body {
  background-color: var(--void);
  background-image:
    radial-gradient(circle at 50% 50%, rgba(188, 0, 255, 0.05) 0%, transparent 50%),
    radial-gradient(circle at 10% 20%, rgba(162, 231, 255, 0.03) 0%, transparent 40%);
  background-attachment: fixed;
  color: var(--on-surface);
  font-family: 'JetBrains Mono', ui-monospace, monospace;
}

.headline {
  font-family: 'Sora', ui-sans-serif, system-ui, sans-serif;
  font-weight: 600;
  letter-spacing: 0.05em;
}

.label-xs {
  font-family: 'JetBrains Mono', ui-monospace, monospace;
  font-size: 10px;
  font-weight: 700;
  line-height: 12px;
  letter-spacing: 0.2em;
  text-transform: uppercase;
}

.glass-panel {
  background: rgba(18, 18, 28, 0.6);
  backdrop-filter: blur(20px);
  -webkit-backdrop-filter: blur(20px);
  border: 1px solid rgba(255, 255, 255, 0.1);
}

.ghost-border {
  border: 1px solid rgba(80, 66, 85, 0.3);
  position: relative;
}
.ghost-border::before,
.ghost-border::after {
  content: '';
  position: absolute;
  width: 8px;
  height: 8px;
  border: 1px solid var(--primary-container);
  opacity: 0;
  transition: opacity 0.3s;
}
.ghost-border::before {
  top: -1px;
  left: -1px;
  border-right: none;
  border-bottom: none;
}
.ghost-border::after {
  bottom: -1px;
  right: -1px;
  border-left: none;
  border-top: none;
}
.ghost-border:hover::before,
.ghost-border:hover::after {
  opacity: 1;
}

.trinity-glow-exort     { box-shadow: 0 0 20px -5px rgba(255, 181, 158, 0.4); }
.trinity-glow-quas      { box-shadow: 0 0 20px -5px rgba(162, 231, 255, 0.4); }
.trinity-glow-wex       { box-shadow: 0 0 20px -5px rgba(188,   0, 255, 0.4); }

.progress-segment       { width: 8%; height: 4px; background: var(--surface-container-highest); margin-right: 2%; }
.progress-segment.active-exort { background: var(--tertiary);  box-shadow: 0 0 8px var(--tertiary); }
.progress-segment.active-quas  { background: var(--secondary); box-shadow: 0 0 8px var(--secondary); }
.progress-segment.active-wex   { background: var(--primary);   box-shadow: 0 0 8px var(--primary); }

.btn-arcane {
  background: transparent;
  border: 1px solid rgba(157, 139, 160, 0.5);
  clip-path: polygon(10px 0, 100% 0, 100% calc(100% - 10px), calc(100% - 10px) 100%, 0 100%, 0 10px);
  transition: all 0.2s ease;
  padding: 0.375rem 1rem;
}
.btn-arcane:hover {
  background: rgba(188, 0, 255, 0.1);
  border-color: var(--primary-container);
  box-shadow: 0 0 10px rgba(188, 0, 255, 0.3);
}
.btn-arcane.danger:hover {
  background: rgba(255, 180, 171, 0.1);
  border-color: var(--error);
  box-shadow: 0 0 10px rgba(255, 180, 171, 0.3);
}

.heartbeat-dot {
  position: relative;
  display: inline-block;
  width: 8px;
  height: 8px;
  border-radius: 9999px;
  background: var(--secondary);
}
.heartbeat-dot::before {
  content: '';
  position: absolute;
  inset: 0;
  border-radius: 9999px;
  background: var(--secondary);
  opacity: 0.75;
  animation: heartbeat-ping 1.6s ease-out infinite;
}
@keyframes heartbeat-ping {
  0%   { transform: scale(1);   opacity: 0.75; }
  100% { transform: scale(2.4); opacity: 0; }
}

#toast-host {
  position: fixed;
  right: 24px;
  bottom: 48px;
  z-index: 100;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.toast {
  background: rgba(147, 0, 10, 0.25);
  border: 1px solid var(--error);
  color: var(--error);
  padding: 12px 16px;
  border-radius: 4px;
  font-family: 'JetBrains Mono', ui-monospace, monospace;
  font-size: 12px;
  letter-spacing: 0.1em;
  animation: toast-in 0.2s ease-out;
}
@keyframes toast-in {
  from { transform: translateX(40px); opacity: 0; }
  to   { transform: translateX(0);    opacity: 1; }
}

::-webkit-scrollbar         { width: 6px; }
::-webkit-scrollbar-track   { background: transparent; }
::-webkit-scrollbar-thumb   { background: rgba(80, 66, 85, 0.5); border-radius: 3px; }
::-webkit-scrollbar-thumb:hover { background: rgba(188, 0, 255, 0.5); }
```

- [ ] **Step 3: Write the JS file**

Create `/home/caleb/invoker/invoker/web/static/js/invoker.js`:

```javascript
// Invoker — minimal client-side glue.
// 1) Inject CSRF header on every HTMX request.
// 2) Render server-issued error fragments as toasts.

(function () {
  function getCookie(name) {
    const m = document.cookie.match(new RegExp('(?:^|; )' + name + '=([^;]*)'));
    return m ? decodeURIComponent(m[1]) : null;
  }

  document.body.addEventListener('htmx:configRequest', function (evt) {
    const token = getCookie('invoker_csrf');
    if (token) evt.detail.headers['X-CSRF-Token'] = token;
  });

  function showToast(message) {
    const host = document.getElementById('toast-host');
    if (!host) return;
    const el = document.createElement('div');
    el.className = 'toast';
    el.textContent = message;
    host.appendChild(el);
    setTimeout(function () { el.remove(); }, 5000);
  }

  document.body.addEventListener('htmx:responseError', function (evt) {
    const xhr = evt.detail.xhr;
    // The server returns a small HTML fragment with a .toast div inside.
    const match = xhr.responseText.match(/<div class="toast"[^>]*>([\s\S]*?)<\/div>/);
    showToast(match ? match[1].trim() : 'Request failed (' + xhr.status + ')');
  });

  document.body.addEventListener('htmx:sseError', function () {
    showToast('Daemon halted — live updates lost');
  });
})();
```

- [ ] **Step 4: Sanity-check image MIME via Python**

Run:

```bash
cd /home/caleb/invoker && uv run python -c "
from pathlib import Path
for p in ['exort.jpg', 'quas.jpg', 'wex.jpg']:
    f = Path('invoker/web/static/img') / p
    assert f.exists() and f.stat().st_size > 100_000, p
print('ok')
"
```

Expected: prints `ok`.

- [ ] **Step 5: Commit**

```bash
cd /home/caleb/invoker
git add invoker/web/static
git commit -m "feat(web): static assets — orb images, glass/ghost CSS, HTMX CSRF + toast JS"
```

---

## Task 8: FastAPI app factory + base template

**Files:**
- Create: `/home/caleb/invoker/invoker/web/deps.py`
- Create: `/home/caleb/invoker/invoker/web/app.py`
- Create: `/home/caleb/invoker/invoker/web/templates/base.html`
- Create: `/home/caleb/invoker/tests/web/conftest.py`

- [ ] **Step 1: Write the test fixture**

Create `/home/caleb/invoker/tests/web/conftest.py`:

```python
"""Shared fixtures for web tests."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest

from invoker.db.migrations import apply_schema
from invoker.kernel import guardrails, ledger
from invoker.web.app import create_app
from invoker.web.broker import EventBroker


_GUARDRAILS_TOML = """\
[tiers.0]
default_policy = "allow"
tools = ["vault.read"]

[tiers.1]
default_policy = "allow"
tools = ["vault.write", "journal.append"]

[tiers.2]
default_policy = "propose"
tools = ["calendar.add", "email.send"]

[tiers.3]
default_policy = "block"
tools = ["file.delete"]

[thresholds]
tier3_usd_per_call = 0.50

[unknown_tool_policy]
default_tier = 3
"""

_BUDGETS_TOML = """\
[caps]
daily_usd = 10.0
weekly_usd = 50.0
monthly_usd = 200.0

[rate_limits]
sdk_calls_per_hour = 30
sdk_calls_per_day = 200

[pricing]
"""


@pytest.fixture
async def seeded_root(invoker_root: Path) -> Path:
    """invoker_root + applied schema + reloaded config."""
    (invoker_root / "etc" / "guardrails.toml").write_text(
        _GUARDRAILS_TOML, encoding="utf-8"
    )
    (invoker_root / "etc" / "budgets.toml").write_text(_BUDGETS_TOML, encoding="utf-8")
    await apply_schema()
    guardrails.reload()
    ledger.reload()
    return invoker_root


@pytest.fixture
async def broker() -> EventBroker:
    return EventBroker()


@pytest.fixture
async def client(seeded_root: Path, broker: EventBroker) -> AsyncIterator[httpx.AsyncClient]:
    """ASGI-transport HTTPX client — no network, in-process FastAPI."""
    app = create_app(broker=broker)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
```

- [ ] **Step 2: Write the failing test**

Create `/home/caleb/invoker/tests/web/test_dashboard.py` (placeholder smoke — will be expanded in Task 10):

```python
"""Dashboard smoke — Task 8 only asserts the app boots and base template renders."""

from __future__ import annotations

import httpx


async def test_root_returns_200_and_sets_csrf_cookie(client: httpx.AsyncClient) -> None:
    r = await client.get("/")
    assert r.status_code == 200
    assert "INVOKER//" in r.text
    # CSRF cookie issued on first GET.
    assert "invoker_csrf" in r.cookies


async def test_static_image_served(client: httpx.AsyncClient) -> None:
    r = await client.get("/static/img/exort.jpg")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("image/")
```

- [ ] **Step 3: Run test to verify it fails**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_dashboard.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'invoker.web.app'`.

- [ ] **Step 4: Implement deps.py**

Create `/home/caleb/invoker/invoker/web/deps.py`:

```python
"""FastAPI dependencies — broker, csrf verify, templates."""

from __future__ import annotations

from pathlib import Path

from fastapi import HTTPException, Request, Response
from fastapi.templating import Jinja2Templates

from invoker.web import csrf
from invoker.web.broker import EventBroker

TEMPLATES_DIR = Path(__file__).parent / "templates"
STATIC_DIR = Path(__file__).parent / "static"

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def get_broker(request: Request) -> EventBroker:
    broker = getattr(request.app.state, "broker", None)
    if broker is None:
        raise RuntimeError("broker not attached to app.state")
    return broker


def ensure_csrf_cookie(request: Request, response: Response) -> str:
    """Issue a fresh CSRF cookie if one isn't already set."""
    existing = request.cookies.get("invoker_csrf")
    if existing and csrf.verify(existing):
        return existing
    token = csrf.issue()
    response.set_cookie(
        "invoker_csrf",
        token,
        httponly=False,  # JS must read it to put in X-CSRF-Token
        samesite="strict",
        max_age=csrf.MAX_AGE_S,
    )
    return token


def verify_csrf(request: Request) -> None:
    """Reject the request if cookie + header don't match a valid token.

    Raises 403 HTTPException with a toast-shaped body.
    """
    cookie = request.cookies.get("invoker_csrf", "")
    header = request.headers.get("X-CSRF-Token", "")
    if not cookie or cookie != header or not csrf.verify(cookie):
        raise HTTPException(
            status_code=403,
            detail='<div class="toast">Session stale — refresh the page</div>',
        )
```

- [ ] **Step 5: Implement app.py**

Create `/home/caleb/invoker/invoker/web/app.py`:

```python
"""FastAPI application factory.

Single entry point: create_app(broker). The broker is owned by the daemon
(so the kernel can publish via a registered ledger listener) and attached
to app.state for route-level access.
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from invoker.web import csrf
from invoker.web.broker import EventBroker
from invoker.web.deps import STATIC_DIR


def create_app(*, broker: EventBroker) -> FastAPI:
    csrf.reload()
    app = FastAPI(title="Invoker Web Control Centre", docs_url=None, redoc_url=None)
    app.state.broker = broker
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    # HTTPException handler — return the `.detail` as HTML when it looks like a fragment.
    from fastapi.exceptions import HTTPException
    from fastapi.responses import HTMLResponse as _HTML

    @app.exception_handler(HTTPException)
    async def html_http_handler(request: Request, exc: HTTPException) -> _HTML:
        body = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
        if not body.lstrip().startswith("<"):
            body = f'<div class="toast">{body}</div>'
        return _HTML(content=body, status_code=exc.status_code)

    # Register routes — imported here to avoid circular imports.
    from invoker.web.routes import (
        archives,
        dashboard,
        events,
        partials,
        proposals,
        system,
        tasks,
    )
    app.include_router(dashboard.router)
    app.include_router(tasks.router)
    app.include_router(proposals.router)
    app.include_router(archives.router)
    app.include_router(events.router)
    app.include_router(partials.router)
    app.include_router(system.router)

    return app
```

- [ ] **Step 6: Write the base template**

Create `/home/caleb/invoker/invoker/web/templates/base.html`:

```html
<!DOCTYPE html>
<html lang="en" class="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{% block title %}INVOKER//{% endblock %}</title>
<link rel="stylesheet" href="/static/css/invoker.css">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;700&family=Sora:wght@400;600;700&display=swap" rel="stylesheet">
<link href="https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:wght,FILL@100..700,0..1&display=swap" rel="stylesheet">
<script src="https://cdn.tailwindcss.com?plugins=forms"></script>
<script>
  tailwind.config = {
    darkMode: 'class',
    theme: {
      extend: {
        colors: {
          surface: '#131318',
          'surface-container': '#1f1f25',
          'surface-container-low': '#1b1b20',
          'surface-container-high': '#2a292f',
          'surface-container-highest': '#35343a',
          'surface-container-lowest': '#0e0e13',
          'on-surface': '#e4e1e9',
          'on-surface-variant': '#d4c0d7',
          outline: '#9d8ba0',
          'outline-variant': '#504255',
          primary: '#ebb2ff',
          'primary-container': '#bc00ff',
          secondary: '#a2e7ff',
          tertiary: '#ffb59e',
          error: '#ffb4ab',
          'error-container': '#93000a'
        }
      }
    }
  }
</script>
<script src="https://unpkg.com/htmx.org@2.0.3"></script>
<script src="https://unpkg.com/htmx-ext-sse@2.2.2"></script>
</head>
<body hx-ext="sse" sse-connect="/events" class="min-h-screen flex flex-col">

<div id="alert-banner" sse-swap="alert">
  {% block alert_banner %}{% include "partials/alert_banner.html" %}{% endblock %}
</div>

<header class="border-b border-outline-variant/30 bg-surface/80 backdrop-blur-xl sticky top-0 z-40 flex justify-between items-center w-full px-10 h-16">
  <div class="flex items-center gap-8">
    <a href="/" class="headline text-2xl text-primary tracking-tighter">INVOKER//</a>
    <nav class="hidden md:flex gap-6 h-full items-center">
      <a href="/" class="label-xs {% if active == 'dashboard' %}text-primary border-b-2 border-primary{% else %}text-on-surface-variant hover:text-on-surface{% endif %} h-full flex items-center pb-1">Dashboard</a>
      <a href="/archives" class="label-xs {% if active == 'archives' %}text-primary border-b-2 border-primary{% else %}text-on-surface-variant hover:text-on-surface{% endif %} h-full flex items-center pb-1">Archives</a>
      <span class="label-xs text-on-surface-variant/40 cursor-not-allowed" title="Plan 3+">System Health</span>
      <span class="label-xs text-on-surface-variant/40 cursor-not-allowed" title="Plan 3+">Agents</span>
    </nav>
  </div>
  <div class="flex items-center gap-4">
    <button hx-post="/system/kill"
            hx-confirm="Halt the daemon? This touches ~/invoker/STOP."
            hx-target="#alert-banner"
            class="btn-arcane danger label-xs text-error">
      GLOBAL STOP
    </button>
  </div>
</header>

<aside class="fixed left-0 top-16 bottom-0 hidden lg:flex flex-col w-64 border-r border-outline-variant/20 bg-surface-container-lowest/90 backdrop-blur-2xl z-30">
  <div class="p-6 border-b border-outline-variant/20">
    <div class="label-xs text-tertiary">KERNEL LAYERS</div>
  </div>
  <nav class="flex-1 py-4 flex flex-col gap-1">
    <div class="flex items-center gap-3 px-6 py-3">
      <img src="/static/img/exort.jpg" alt="Exort" class="w-6 h-6 rounded-full object-cover">
      <span class="label-xs">Scheduler</span>
    </div>
    <div class="flex items-center gap-3 px-6 py-3">
      <img src="/static/img/quas.jpg" alt="Quas" class="w-6 h-6 rounded-full object-cover">
      <span class="label-xs">Ledger</span>
    </div>
    <div class="flex items-center gap-3 px-6 py-3">
      <img src="/static/img/wex.jpg" alt="Wex" class="w-6 h-6 rounded-full object-cover">
      <span class="label-xs">Orchestrator</span>
    </div>
  </nav>
</aside>

<main class="flex-1 lg:ml-64 p-10 pb-24">
  {% block content %}{% endblock %}
</main>

<div id="toast-host"></div>

<script src="/static/js/invoker.js"></script>
</body>
</html>
```

- [ ] **Step 7: Write a minimal dashboard route + alert_banner partial so tests pass**

Create `/home/caleb/invoker/invoker/web/routes/dashboard.py`:

```python
"""Dashboard route — GET /."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from invoker.web import queries
from invoker.web.deps import ensure_csrf_cookie, templates

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
async def dashboard(request: Request) -> HTMLResponse:
    state = await queries.dashboard_state()
    trinity = await queries.trinity_metrics()
    response = templates.TemplateResponse(
        request,
        "dashboard.html",
        {"active": "dashboard", "state": state, "trinity": trinity},
    )
    ensure_csrf_cookie(request, response)
    return response
```

Create `/home/caleb/invoker/invoker/web/templates/partials/alert_banner.html`:

```html
{# Rendered empty unless an alert is active. SSE swaps the inner content. #}
{% if banner is defined and banner %}
<div class="w-full bg-error-container/20 border-b border-error/30 py-2 px-10 flex items-center justify-center gap-4">
  <span class="material-symbols-outlined text-error text-[18px]">warning</span>
  <span class="label-xs text-error">{{ banner }}</span>
</div>
{% endif %}
```

Create `/home/caleb/invoker/invoker/web/templates/dashboard.html` (minimal placeholder — fleshed out in Task 10):

```html
{% extends "base.html" %}
{% block title %}INVOKER// Dashboard{% endblock %}
{% block content %}
<div class="max-w-[1600px] mx-auto">
  <h1 class="headline text-2xl mb-6">INVOKER//</h1>
  <p class="label-xs text-on-surface-variant">Dashboard placeholder — fleshed out in Task 10.</p>
</div>
{% endblock %}
```

Create stub modules required by `app.py`'s router imports — these will be implemented in their own tasks but need to exist now so the app boots:

For each of `tasks.py`, `proposals.py`, `archives.py`, `events.py`, `partials.py`, `system.py`, create `/home/caleb/invoker/invoker/web/routes/<name>.py`:

```python
"""Stub — implemented in a later task."""

from fastapi import APIRouter

router = APIRouter()
```

Run this one-liner to create all six stubs:

```bash
for f in tasks proposals archives events partials system; do
  cat > /home/caleb/invoker/invoker/web/routes/$f.py <<'EOF'
"""Stub — implemented in a later task."""

from fastapi import APIRouter

router = APIRouter()
EOF
done
```

- [ ] **Step 8: Run test to verify it passes**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_dashboard.py -v
```

Expected: 2 PASSED.

- [ ] **Step 9: Commit**

```bash
cd /home/caleb/invoker
git add invoker/web tests/web/conftest.py tests/web/test_dashboard.py
git commit -m "feat(web): FastAPI app factory + base template + dashboard scaffold"
```

---

## Task 9: Trinity orbs + dashboard partials

**Files:**
- Modify: `/home/caleb/invoker/invoker/web/templates/dashboard.html`
- Create: `/home/caleb/invoker/invoker/web/templates/partials/active_task.html`
- Create: `/home/caleb/invoker/invoker/web/templates/partials/trinity_orbs.html`
- Create: `/home/caleb/invoker/invoker/web/templates/partials/proposal_card.html`
- Create: `/home/caleb/invoker/invoker/web/templates/partials/proposal_list.html`
- Create: `/home/caleb/invoker/invoker/web/templates/partials/health_panel.html`
- Create: `/home/caleb/invoker/invoker/web/templates/partials/cost_panel.html`
- Create: `/home/caleb/invoker/invoker/web/templates/partials/queue_list.html`
- Create: `/home/caleb/invoker/invoker/web/templates/partials/recent_list.html`

- [ ] **Step 1: Extend the failing test**

Append to `/home/caleb/invoker/tests/web/test_dashboard.py`:

```python
async def test_dashboard_renders_three_columns(client, seeded_root) -> None:
    r = await client.get("/")
    assert r.status_code == 200
    # Trinity orb names from kernel layers
    assert "Scheduler" in r.text or "EXORT" in r.text.upper()
    assert "Ledger" in r.text or "QUAS" in r.text.upper()
    assert "Orchestrator" in r.text or "WEX" in r.text.upper()
    # Centre panel
    assert "Pending Directives" in r.text or "PENDING DIRECTIVES" in r.text.upper()
    # Right column
    assert "Daemon Core" in r.text or "DAEMON CORE" in r.text.upper()
    assert "Resource Consumption" in r.text or "TODAY" in r.text.upper()


async def test_dashboard_lists_queued_tasks(client, seeded_root) -> None:
    from invoker.kernel.contract import Budget, Contract
    from invoker.kernel.queue import enqueue

    await enqueue(
        Contract(
            id="qx",
            goal="queued task goal",
            tier_ceiling=1,
            budget=Budget(max_usd=0.1, max_turns=1, max_wallclock_s=10),
            handler="noop",
        )
    )

    r = await client.get("/")
    assert "queued task goal" in r.text


async def test_dashboard_renders_pending_proposals(client, seeded_root) -> None:
    import json
    import time

    from invoker.db.connection import get_db
    from invoker.kernel.contract import Budget, Contract
    from invoker.kernel.queue import enqueue

    await enqueue(
        Contract(
            id="t1",
            goal="parent task",
            tier_ceiling=2,
            budget=Budget(max_usd=0.1, max_turns=1, max_wallclock_s=10),
            handler="noop",
        )
    )
    async with get_db() as db:
        await db.execute(
            "INSERT INTO proposals (id, task_id, tool_name, tool_args_json, "
            "rationale, estimated_usd, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("p1", "t1", "calendar.add", json.dumps({"title": "Sync"}),
             "Found explicit meeting request", 0.04, "pending", int(time.time())),
        )

    r = await client.get("/")
    assert "calendar.add" in r.text
    assert "Found explicit meeting request" in r.text
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_dashboard.py -v
```

Expected: the new tests FAIL — placeholder dashboard doesn't yet render the columns.

- [ ] **Step 3: Write all the partials**

Create `/home/caleb/invoker/invoker/web/templates/partials/trinity_orbs.html`:

```html
<div id="trinity-orbs" hx-get="/partials/trinity" hx-trigger="sse:trinity.tick from:body, every 5s">
  <div class="glass-panel ghost-border rounded-lg p-4 flex flex-col gap-6 relative overflow-hidden">
    <div class="absolute inset-0 opacity-10 pointer-events-none" style="background-image: radial-gradient(#9d8ba0 1px, transparent 1px); background-size: 20px 20px;"></div>
    <h2 class="label-xs text-on-surface-variant text-center border-b border-white/10 pb-2">CORE ELEMENTAL STATE</h2>
    <div class="flex flex-col gap-6 items-center py-4">
      <div class="relative">
        <img src="/static/img/exort.jpg" alt="Exort" class="w-24 h-24 rounded-full object-cover border border-tertiary/30 trinity-glow-exort">
        <div class="absolute -right-12 top-1/2 -translate-y-1/2 text-[10px] text-tertiary">SCHED<br>{{ trinity.exort_events_per_5min }}/5m</div>
      </div>
      <div class="relative">
        <img src="/static/img/quas.jpg" alt="Quas" class="w-24 h-24 rounded-full object-cover border border-secondary/30 trinity-glow-quas">
        <div class="absolute -left-12 top-1/2 -translate-y-1/2 text-[10px] text-secondary text-right">LEDGER<br>{{ trinity.quas_cost_rows_per_hour }}/hr</div>
      </div>
      <div class="relative">
        <img src="/static/img/wex.jpg" alt="Wex" class="w-24 h-24 rounded-full object-cover border border-primary/30 trinity-glow-wex">
        <div class="absolute -right-12 top-1/2 -translate-y-1/2 text-[10px] text-primary">ORCH<br>{{ trinity.wex_active_progress_pct }}%</div>
      </div>
    </div>
  </div>
</div>
```

Create `/home/caleb/invoker/invoker/web/templates/partials/active_task.html`:

```html
<div id="active-task" hx-get="/partials/active_task" hx-trigger="sse:task.started from:body, sse:task.done from:body, sse:task.halted from:body">
  <div class="glass-panel ghost-border rounded-lg overflow-hidden">
    <div class="border-b border-white/10 px-4 py-2 flex items-center justify-between bg-white/5">
      <div class="flex items-center gap-2">
        <span class="material-symbols-outlined text-primary text-[14px]">memory</span>
        <span class="label-xs">ACTIVE SEQUENCE</span>
      </div>
      {% if state.running %}
      <span class="label-xs text-primary animate-pulse">RUNNING</span>
      {% else %}
      <span class="label-xs text-on-surface-variant/60">IDLE</span>
      {% endif %}
    </div>
    <div class="p-4 flex flex-col gap-3">
      {% if state.running %}
      <a href="/task/{{ state.running.id }}" class="headline text-lg text-on-surface hover:text-primary">{{ state.running.goal }}</a>
      <p class="text-xs text-on-surface-variant/70">id: {{ state.running.id }}</p>
      <div class="mt-2">
        <div class="flex justify-between text-[10px] text-on-surface-variant mb-1">
          <span>PROGRESS</span>
          <span>{{ trinity.wex_active_progress_pct }}%</span>
        </div>
        <div class="flex w-full">
          {% for i in range(10) %}
            {% if i < (trinity.wex_active_progress_pct // 10) %}
              <div class="progress-segment active-wex"></div>
            {% else %}
              <div class="progress-segment"></div>
            {% endif %}
          {% endfor %}
        </div>
      </div>
      {% else %}
      <p class="text-on-surface-variant/60 text-sm">No task currently executing.</p>
      {% endif %}
    </div>
  </div>
</div>
```

Create `/home/caleb/invoker/invoker/web/templates/partials/proposal_card.html`:

```html
<div id="proposal-{{ p.id }}" class="bg-surface-container-highest/40 border border-outline-variant/30 rounded p-4 relative overflow-hidden hover:border-secondary/50 transition-colors">
  <div class="absolute left-0 top-0 bottom-0 w-1 bg-secondary"></div>
  <div class="flex justify-between items-start mb-3">
    <div>
      <h4 class="text-sm text-on-surface font-bold">{{ p.tool_name }}</h4>
      <div class="text-[10px] text-on-surface-variant mt-1">task: {{ p.task_id }}</div>
    </div>
    <div class="text-right">
      <div class="text-[10px] text-secondary">EST. COST</div>
      <div class="text-xs text-on-surface">${{ "%.2f"|format(p.estimated_usd) }}</div>
    </div>
  </div>
  <div class="bg-black/40 p-3 rounded border border-white/5 text-xs text-on-surface-variant/80 mb-4">
    <span class="text-secondary opacity-50">&gt; Rationale:</span> {{ p.rationale }}<br>
    <span class="text-secondary opacity-50">&gt; Args:</span> <code>{{ p.tool_args|tojson }}</code>
  </div>
  <div class="flex gap-3 mt-auto pt-2 border-t border-white/5">
    <button hx-post="/proposal/{{ p.id }}/approve" hx-target="#proposal-{{ p.id }}" hx-swap="outerHTML" class="btn-arcane label-xs text-secondary">APPROVE</button>
    <button hx-post="/proposal/{{ p.id }}/deny" hx-target="#proposal-{{ p.id }}" hx-swap="outerHTML" class="btn-arcane danger label-xs text-error">DENY</button>
  </div>
</div>
```

Create `/home/caleb/invoker/invoker/web/templates/partials/proposal_list.html`:

```html
<div id="proposal-list" hx-get="/partials/proposals" hx-trigger="sse:proposal.created from:body, sse:proposal.resolved from:body">
  <div class="glass-panel ghost-border rounded-lg flex flex-col">
    <div class="border-b border-white/10 px-6 py-4 flex items-center justify-between bg-surface-container/50">
      <div class="flex items-center gap-3">
        <span class="material-symbols-outlined text-secondary">gavel</span>
        <h2 class="headline text-xl">Pending Directives</h2>
      </div>
      <div class="px-2 py-1 bg-secondary/10 border border-secondary/30 rounded text-secondary text-[10px]">TIER-2 APPROVAL REQ</div>
    </div>
    <div class="p-6 flex flex-col gap-4 overflow-y-auto">
      {% if state.pending_proposals %}
        {% for p in state.pending_proposals %}
          {% include "partials/proposal_card.html" %}
        {% endfor %}
      {% else %}
        <p class="text-on-surface-variant/60 text-sm italic">No pending proposals.</p>
      {% endif %}
    </div>
  </div>
</div>
```

Create `/home/caleb/invoker/invoker/web/templates/partials/health_panel.html`:

```html
<div id="health-panel" hx-get="/partials/health" hx-trigger="sse:health.tick from:body, every 5s">
  <div class="glass-panel ghost-border rounded-lg p-4">
    <div class="flex items-center justify-between mb-4 border-b border-white/10 pb-2">
      <span class="label-xs">DAEMON CORE</span>
      <span class="heartbeat-dot"></span>
    </div>
    <div class="grid grid-cols-2 gap-4">
      <div>
        <div class="text-[10px] text-on-surface-variant">STATUS</div>
        <div class="text-secondary">{{ state.health.status|upper }}</div>
      </div>
      <div>
        <div class="text-[10px] text-on-surface-variant">LAST EVENT</div>
        <div class="text-on-surface">{% if state.health.last_event_age_s is not none %}{{ state.health.last_event_age_s }}s ago{% else %}—{% endif %}</div>
      </div>
      <div>
        <div class="text-[10px] text-on-surface-variant">QUEUE DEPTH</div>
        <div class="text-primary">{{ state.health.queue_depth }}</div>
      </div>
      <div>
        <div class="text-[10px] text-on-surface-variant">STOP FILE</div>
        <div class="{% if state.health.stop_file_present %}text-error{% else %}text-on-surface{% endif %}">{{ 'PRESENT' if state.health.stop_file_present else 'absent' }}</div>
      </div>
    </div>
  </div>
</div>
```

Create `/home/caleb/invoker/invoker/web/templates/partials/cost_panel.html`:

```html
<div id="cost-panel" hx-get="/partials/cost" hx-trigger="sse:cost.tick from:body, every 10s">
  <div class="glass-panel ghost-border rounded-lg p-4 flex flex-col gap-4">
    <div class="label-xs border-b border-white/10 pb-2 flex justify-between">
      <span>RESOURCE CONSUMPTION</span>
      <span class="material-symbols-outlined text-[14px] text-tertiary">attach_money</span>
    </div>
    <div class="flex justify-between items-end">
      <div>
        <div class="text-[10px] text-on-surface-variant">TODAY</div>
        <div class="headline text-2xl text-on-surface">${{ "%.2f"|format(state.cost_today.total_usd) }}</div>
      </div>
    </div>
    <div class="mt-2 space-y-2">
      {% for row in state.cost_today.by_agent[:5] %}
      <div class="flex justify-between items-center text-xs">
        <span class="text-on-surface-variant">{{ row.agent_name }}</span>
        <span class="text-tertiary">${{ "%.2f"|format(row.usd_cost) }}</span>
      </div>
      {% else %}
      <div class="text-on-surface-variant/60 text-xs italic">No spend today.</div>
      {% endfor %}
    </div>
  </div>
</div>
```

Create `/home/caleb/invoker/invoker/web/templates/partials/queue_list.html`:

```html
<div id="queue-list" hx-get="/partials/queue" hx-trigger="sse:task.queued from:body, sse:task.started from:body">
  <div class="glass-panel ghost-border rounded-lg p-4 flex flex-col min-h-[200px]">
    <div class="label-xs border-b border-white/10 pb-2 mb-4">TASK QUEUE</div>
    <div class="flex flex-col gap-2 overflow-y-auto pr-1">
      {% for t in state.queued %}
      <div class="p-2 bg-white/5 border border-white/10 rounded flex items-center justify-between opacity-80">
        <a href="/task/{{ t.id }}" class="flex items-center gap-2 flex-1 truncate">
          <span class="material-symbols-outlined text-[14px] text-on-surface-variant">hourglass_empty</span>
          <span class="text-xs text-on-surface truncate">{{ t.goal }}</span>
        </a>
        <span class="text-[10px] text-on-surface-variant">QUEUED</span>
      </div>
      {% else %}
      <p class="text-on-surface-variant/60 text-xs italic">Empty queue.</p>
      {% endfor %}
    </div>
  </div>
</div>
```

Create `/home/caleb/invoker/invoker/web/templates/partials/recent_list.html`:

```html
<div id="recent-list" hx-get="/partials/recent" hx-trigger="sse:task.done from:body, sse:task.halted from:body, sse:task.failed from:body">
  <div class="glass-panel ghost-border rounded-lg p-4 flex flex-col min-h-[200px]">
    <div class="label-xs border-b border-white/10 pb-2 mb-4">RECENT</div>
    <div class="flex flex-col gap-2 overflow-y-auto pr-1">
      {% for t in state.recent %}
      <div class="p-2 bg-black/40 border border-white/5 rounded flex items-center justify-between">
        <a href="/task/{{ t.id }}" class="flex items-center gap-2 flex-1 truncate">
          {% if t.status == 'done' %}
            <span class="material-symbols-outlined text-[14px] text-primary">check_circle</span>
          {% elif t.status == 'halted' %}
            <span class="material-symbols-outlined text-[14px] text-error">stop_circle</span>
          {% else %}
            <span class="material-symbols-outlined text-[14px] text-tertiary">error</span>
          {% endif %}
          <span class="text-xs text-on-surface-variant truncate">{{ t.goal }}</span>
        </a>
        <span class="text-[10px] {% if t.status == 'done' %}text-primary{% elif t.status == 'halted' %}text-error{% else %}text-tertiary{% endif %}">{{ t.status|upper }}</span>
      </div>
      {% endfor %}
    </div>
  </div>
</div>
```

Replace `/home/caleb/invoker/invoker/web/templates/dashboard.html` entirely with:

```html
{% extends "base.html" %}
{% block title %}INVOKER// Dashboard{% endblock %}
{% block content %}
<div class="max-w-[1600px] mx-auto grid grid-cols-1 xl:grid-cols-12 gap-8">

  <section class="xl:col-span-3 flex flex-col gap-6">
    {% include "partials/active_task.html" %}
    {% include "partials/trinity_orbs.html" %}
  </section>

  <section class="xl:col-span-6 flex flex-col gap-6">
    {% include "partials/proposal_list.html" %}
  </section>

  <section class="xl:col-span-3 flex flex-col gap-6">
    {% include "partials/health_panel.html" %}
    {% include "partials/cost_panel.html" %}
    {% include "partials/queue_list.html" %}
    {% include "partials/recent_list.html" %}
  </section>

</div>
{% endblock %}
```

- [ ] **Step 4: Run test to verify it passes**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_dashboard.py -v
```

Expected: 5 PASSED.

- [ ] **Step 5: Commit**

```bash
cd /home/caleb/invoker
git add invoker/web/templates tests/web/test_dashboard.py
git commit -m "feat(web): dashboard 3-column layout with all partials"
```

---

## Task 10: Partials endpoint (re-render named partials)

**Files:**
- Modify: `/home/caleb/invoker/invoker/web/routes/partials.py`
- Create: `/home/caleb/invoker/tests/web/test_partials.py`

- [ ] **Step 1: Write the failing test**

Create `/home/caleb/invoker/tests/web/test_partials.py`:

```python
"""GET /partials/{name} re-renders a single partial against current DB state."""

from __future__ import annotations

import httpx
import pytest


@pytest.mark.parametrize(
    "name,expected_substring",
    [
        ("queue", "TASK QUEUE"),
        ("recent", "RECENT"),
        ("active_task", "ACTIVE SEQUENCE"),
        ("trinity", "CORE ELEMENTAL STATE"),
        ("cost", "RESOURCE CONSUMPTION"),
        ("health", "DAEMON CORE"),
        ("proposals", "Pending Directives"),
    ],
)
async def test_partial_renders(client: httpx.AsyncClient, name: str, expected_substring: str) -> None:
    r = await client.get(f"/partials/{name}")
    assert r.status_code == 200
    assert expected_substring in r.text


async def test_partial_unknown_returns_404(client: httpx.AsyncClient) -> None:
    r = await client.get("/partials/does-not-exist")
    assert r.status_code == 404
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_partials.py -v
```

Expected: most FAIL — the stub `partials.py` has no routes.

- [ ] **Step 3: Implement partials.py**

Replace `/home/caleb/invoker/invoker/web/routes/partials.py`:

```python
"""GET /partials/{name} — re-render one named partial from current DB state.

Used by HTMX after SSE notifications and as the cheap heartbeat refresh on
slow-moving panels.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse

from invoker.web import queries
from invoker.web.deps import templates

router = APIRouter()

_PARTIAL_TEMPLATE_MAP = {
    "queue": "partials/queue_list.html",
    "recent": "partials/recent_list.html",
    "active_task": "partials/active_task.html",
    "trinity": "partials/trinity_orbs.html",
    "cost": "partials/cost_panel.html",
    "health": "partials/health_panel.html",
    "proposals": "partials/proposal_list.html",
}


@router.get("/partials/{name}", response_class=HTMLResponse)
async def render_partial(request: Request, name: str) -> HTMLResponse:
    tmpl = _PARTIAL_TEMPLATE_MAP.get(name)
    if tmpl is None:
        raise HTTPException(
            status_code=404,
            detail='<div class="toast">Unknown partial</div>',
        )

    state = await queries.dashboard_state()
    trinity = await queries.trinity_metrics()
    return templates.TemplateResponse(
        request,
        tmpl,
        {"state": state, "trinity": trinity},
    )
```

- [ ] **Step 4: Run test to verify it passes**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_partials.py -v
```

Expected: 8 PASSED.

- [ ] **Step 5: Commit**

```bash
cd /home/caleb/invoker
git add invoker/web/routes/partials.py tests/web/test_partials.py
git commit -m "feat(web): /partials/{name} endpoint for HTMX SSE refresh"
```

---

## Task 11: Task detail route

**Files:**
- Modify: `/home/caleb/invoker/invoker/web/routes/tasks.py`
- Create: `/home/caleb/invoker/invoker/web/templates/task_detail.html`
- Create: `/home/caleb/invoker/tests/web/test_task_detail.py`

- [ ] **Step 1: Write the failing test**

Create `/home/caleb/invoker/tests/web/test_task_detail.py`:

```python
"""GET /task/{id} — contract, journal tail, cost breakdown, action buttons."""

from __future__ import annotations

import time
from pathlib import Path

import httpx

from invoker.db.connection import get_db
from invoker.kernel.contract import Budget, Contract
from invoker.kernel.queue import enqueue, update


async def _seed_task(task_id: str = "t1") -> None:
    await enqueue(
        Contract(
            id=task_id,
            goal=f"detailed goal {task_id}",
            tier_ceiling=2,
            budget=Budget(max_usd=0.5, max_turns=3, max_wallclock_s=60),
            handler="noop",
        )
    )


async def test_task_detail_renders(client: httpx.AsyncClient, seeded_root: Path) -> None:
    await _seed_task("t1")
    r = await client.get("/task/t1")
    assert r.status_code == 200
    assert "detailed goal t1" in r.text
    assert "Kill" in r.text or "KILL" in r.text
    assert "Retry" in r.text or "RETRY" in r.text


async def test_task_detail_includes_journal_tail(
    client: httpx.AsyncClient, seeded_root: Path
) -> None:
    await _seed_task("t-j")
    jdir = seeded_root / "var" / "tasks" / "t-j"
    jdir.mkdir(parents=True, exist_ok=True)
    (jdir / "journal.md").write_text(
        "[2026-05-26T10:00:00Z] claimed\n[2026-05-26T10:00:01Z] step one\n",
        encoding="utf-8",
    )
    r = await client.get("/task/t-j")
    assert "claimed" in r.text
    assert "step one" in r.text


async def test_task_detail_shows_costs(
    client: httpx.AsyncClient, seeded_root: Path
) -> None:
    await _seed_task("t-c")
    async with get_db() as db:
        await db.execute(
            "INSERT INTO costs (task_id, agent_name, model, input_tokens, "
            "output_tokens, usd_cost, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("t-c", "morning_brief", "claude-sonnet-4-6", 1000, 500, 0.045, int(time.time())),
        )

    r = await client.get("/task/t-c")
    assert "morning_brief" in r.text
    assert "0.04" in r.text  # cost formatted


async def test_task_detail_404_for_unknown(client: httpx.AsyncClient) -> None:
    r = await client.get("/task/no-such-id")
    assert r.status_code == 404
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_task_detail.py -v
```

Expected: FAIL — stub route returns 404 for all paths.

- [ ] **Step 3: Implement tasks.py with GET only (POST actions in Task 12)**

Replace `/home/caleb/invoker/invoker/web/routes/tasks.py`:

```python
"""Task detail + actions."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse

from invoker.web import queries
from invoker.web.deps import ensure_csrf_cookie, templates

router = APIRouter()


@router.get("/task/{task_id}", response_class=HTMLResponse)
async def task_detail(request: Request, task_id: str) -> HTMLResponse:
    data = await queries.task_with_journal(task_id)
    if data is None:
        raise HTTPException(
            status_code=404, detail='<div class="toast">Task not found</div>'
        )
    response = templates.TemplateResponse(
        request,
        "task_detail.html",
        {"active": "dashboard", "data": data},
    )
    ensure_csrf_cookie(request, response)
    return response
```

- [ ] **Step 4: Write the task_detail.html template**

Create `/home/caleb/invoker/invoker/web/templates/task_detail.html`:

```html
{% extends "base.html" %}
{% block title %}INVOKER// Task {{ data.task.id }}{% endblock %}
{% block content %}
<div class="max-w-[1400px] mx-auto grid grid-cols-1 xl:grid-cols-3 gap-8">

  <section class="xl:col-span-2 flex flex-col gap-6">
    <div class="glass-panel ghost-border rounded-lg p-6">
      <div class="flex items-start justify-between mb-3">
        <div>
          <div class="label-xs text-on-surface-variant">TASK • {{ data.task.id }}</div>
          <h1 class="headline text-2xl mt-2">{{ data.task.goal }}</h1>
        </div>
        <div class="flex flex-col items-end gap-1">
          <span class="label-xs {% if data.task.status == 'executing' %}text-primary{% elif data.task.status == 'done' %}text-secondary{% else %}text-on-surface-variant{% endif %}">{{ data.task.status|upper }}</span>
          <span class="text-[10px] text-on-surface-variant">tier ceiling {{ data.task.tier_ceiling }}</span>
        </div>
      </div>

      <div class="grid grid-cols-2 gap-4 mt-4 text-xs">
        <div>
          <div class="label-xs text-on-surface-variant">PROJECT</div>
          <div>{{ data.task.project_id or '—' }}</div>
        </div>
        <div>
          <div class="label-xs text-on-surface-variant">HANDLER</div>
          <div>{{ data.contract.handler }}</div>
        </div>
        <div>
          <div class="label-xs text-on-surface-variant">BUDGET (USD)</div>
          <div>${{ "%.2f"|format(data.contract.budget.max_usd) }}</div>
        </div>
        <div>
          <div class="label-xs text-on-surface-variant">WALLCLOCK</div>
          <div>{{ data.contract.budget.max_wallclock_s }}s</div>
        </div>
      </div>
    </div>

    <div class="glass-panel ghost-border rounded-lg">
      <div class="border-b border-white/10 px-6 py-3 flex items-center justify-between">
        <span class="label-xs">JOURNAL TAIL ({{ data.journal_tail|length }} lines)</span>
      </div>
      <pre class="text-xs text-on-surface-variant overflow-x-auto p-4 max-h-[600px] overflow-y-auto">{% for line in data.journal_tail %}{{ line }}
{% endfor %}{% if not data.journal_tail %}<span class="italic text-on-surface-variant/60">No journal entries yet.</span>{% endif %}</pre>
    </div>
  </section>

  <section class="flex flex-col gap-6">
    <div class="glass-panel ghost-border rounded-lg p-4">
      <div class="label-xs border-b border-white/10 pb-2 mb-3">ACTIONS</div>
      <div class="flex flex-col gap-3">
        <button hx-post="/task/{{ data.task.id }}/kill"
                hx-confirm="Kill task {{ data.task.id }}? It will be marked halted."
                hx-target="body"
                hx-swap="none"
                {% if data.task.status not in ('queued', 'executing') %}disabled{% endif %}
                class="btn-arcane danger label-xs text-error">KILL</button>
        <button hx-post="/task/{{ data.task.id }}/retry"
                hx-target="body"
                hx-swap="none"
                {% if data.task.status not in ('halted', 'failed') %}disabled{% endif %}
                class="btn-arcane label-xs text-primary">RETRY</button>
      </div>
    </div>

    <div class="glass-panel ghost-border rounded-lg p-4">
      <div class="label-xs border-b border-white/10 pb-2 mb-3">COSTS</div>
      {% if data.costs %}
      <div class="flex flex-col gap-2">
        {% for c in data.costs %}
        <div class="flex justify-between items-center text-xs">
          <span class="text-on-surface">{{ c.agent_name or 'unknown' }}</span>
          <span class="text-tertiary">${{ "%.2f"|format(c.usd_cost) }}</span>
        </div>
        <div class="text-[10px] text-on-surface-variant">{{ c.model }} · in={{ c.input_tokens }} out={{ c.output_tokens }}</div>
        {% endfor %}
      </div>
      {% else %}
      <p class="text-xs text-on-surface-variant/60 italic">No cost rows recorded.</p>
      {% endif %}
    </div>
  </section>

</div>
{% endblock %}
```

- [ ] **Step 5: Run test to verify GET-side tests pass**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_task_detail.py -v
```

Expected: 4 PASSED.

- [ ] **Step 6: Commit**

```bash
cd /home/caleb/invoker
git add invoker/web/routes/tasks.py invoker/web/templates/task_detail.html tests/web/test_task_detail.py
git commit -m "feat(web): GET /task/{id} with contract, journal tail, costs"
```

---

## Task 12: Task actions — Kill & Retry (CSRF-protected)

**Files:**
- Modify: `/home/caleb/invoker/invoker/web/routes/tasks.py`
- Create: `/home/caleb/invoker/tests/web/test_task_actions.py`

- [ ] **Step 1: Write the failing test**

Create `/home/caleb/invoker/tests/web/test_task_actions.py`:

```python
"""POST /task/{id}/kill and /retry — CSRF, kernel state mutation, event row, broker."""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx

from invoker.db.connection import get_db
from invoker.kernel.contract import Budget, Contract
from invoker.kernel.queue import enqueue, update


async def _seed(task_id: str = "t1", status: str = "executing") -> None:
    await enqueue(
        Contract(
            id=task_id,
            goal="action test",
            tier_ceiling=1,
            budget=Budget(max_usd=0.1, max_turns=1, max_wallclock_s=10),
            handler="noop",
        )
    )
    if status != "queued":
        await update(task_id, status=status)


async def _csrf_session(client: httpx.AsyncClient) -> dict[str, str]:
    """Prime the CSRF cookie and return headers ready for a POST."""
    r = await client.get("/")
    token = r.cookies["invoker_csrf"]
    return {"X-CSRF-Token": token}


async def test_kill_marks_halted_and_emits_event(
    client: httpx.AsyncClient, seeded_root: Path
) -> None:
    await _seed("t-kill", status="executing")
    headers = await _csrf_session(client)
    r = await client.post("/task/t-kill/kill", headers=headers)
    assert r.status_code == 200

    async with get_db() as db:
        async with db.execute(
            "SELECT status, halt_reason FROM tasks WHERE id=?", ("t-kill",)
        ) as cur:
            row = await cur.fetchone()
    assert row[0] == "halted"
    assert row[1] == "user_killed"

    async with get_db() as db:
        async with db.execute(
            "SELECT event_type FROM events WHERE task_id=? ORDER BY id", ("t-kill",)
        ) as cur:
            events = [r[0] for r in await cur.fetchall()]
    # task.halted is the canonical state-transition event; payload carries the reason.
    assert "task.halted" in events


async def test_retry_requeues_halted_task(
    client: httpx.AsyncClient, seeded_root: Path
) -> None:
    await _seed("t-retry", status="halted")
    headers = await _csrf_session(client)
    r = await client.post("/task/t-retry/retry", headers=headers)
    assert r.status_code == 200

    async with get_db() as db:
        async with db.execute(
            "SELECT status FROM tasks WHERE id=?", ("t-retry",)
        ) as cur:
            row = await cur.fetchone()
    assert row[0] == "queued"

    async with get_db() as db:
        async with db.execute(
            "SELECT event_type FROM events WHERE task_id=? ORDER BY id", ("t-retry",)
        ) as cur:
            events = [r[0] for r in await cur.fetchall()]
    assert "task.queued" in events


async def test_kill_rejects_missing_csrf(
    client: httpx.AsyncClient, seeded_root: Path
) -> None:
    await _seed("t-csrf", status="executing")
    r = await client.post("/task/t-csrf/kill")
    assert r.status_code == 403


async def test_kill_rejects_mismatched_csrf(
    client: httpx.AsyncClient, seeded_root: Path
) -> None:
    await _seed("t-mm", status="executing")
    await client.get("/")  # set cookie
    r = await client.post(
        "/task/t-mm/kill", headers={"X-CSRF-Token": "tampered-token"}
    )
    assert r.status_code == 403


async def test_kill_unknown_task_returns_404(
    client: httpx.AsyncClient, seeded_root: Path
) -> None:
    headers = await _csrf_session(client)
    r = await client.post("/task/nope/kill", headers=headers)
    assert r.status_code == 404


async def test_kill_broadcasts_to_broker(
    client: httpx.AsyncClient, seeded_root: Path
) -> None:
    """The kernel listener registered by app.state.broker must receive the event."""
    from invoker.kernel import ledger
    from invoker.web.broker import EventBroker

    # Attach a fresh broker as a listener.
    received: list[dict] = []
    extra_broker = EventBroker()

    async def listener(event: dict) -> None:
        await extra_broker.publish(event)

    ledger.subscribe(listener)
    try:
        await _seed("t-bk", status="executing")
        headers = await _csrf_session(client)
        await client.post("/task/t-bk/kill", headers=headers)

        async def collect() -> None:
            async for ev in extra_broker.subscribe():
                received.append(ev)
                if any(e["event_type"] == "task.halted" for e in received):
                    return

        await asyncio.wait_for(collect(), timeout=1.0)
        assert any(e["event_type"] == "task.halted" for e in received)
    finally:
        ledger.unsubscribe(listener)
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_task_actions.py -v
```

Expected: FAIL — POST routes not yet defined; 404s.

- [ ] **Step 3: Extend tasks.py with action routes**

Append to `/home/caleb/invoker/invoker/web/routes/tasks.py` (after the existing `task_detail` function):

```python
from fastapi import Depends

from invoker.db.connection import get_db
from invoker.kernel import ledger
from invoker.kernel import queue as kqueue
from invoker.web.deps import verify_csrf


@router.post("/task/{task_id}/kill", response_class=HTMLResponse)
async def kill_task(
    request: Request, task_id: str, _: None = Depends(verify_csrf)
) -> HTMLResponse:
    # Confirm task exists.
    async with get_db() as db:
        async with db.execute(
            "SELECT status FROM tasks WHERE id=?", (task_id,)
        ) as cur:
            row = await cur.fetchone()
    if row is None:
        raise HTTPException(
            status_code=404, detail='<div class="toast">Task no longer exists</div>'
        )
    if row[0] not in ("queued", "executing"):
        raise HTTPException(
            status_code=409,
            detail=f'<div class="toast">Cannot kill task in status {row[0]}</div>',
        )

    await kqueue.update(task_id, status="halted", halt_reason="user_killed")
    # Emit the canonical state-transition event so SSE subscribers can swap
    # active_task / recent_list partials. Payload preserves audit detail.
    await ledger.audit(
        "task.halted",
        task_id=task_id,
        payload={"reason": "user_killed", "actor": "user", "via": "web"},
    )
    return HTMLResponse(
        content='<div class="toast">Task killed</div>', status_code=200
    )


@router.post("/task/{task_id}/retry", response_class=HTMLResponse)
async def retry_task(
    request: Request, task_id: str, _: None = Depends(verify_csrf)
) -> HTMLResponse:
    async with get_db() as db:
        async with db.execute(
            "SELECT status FROM tasks WHERE id=?", (task_id,)
        ) as cur:
            row = await cur.fetchone()
    if row is None:
        raise HTTPException(
            status_code=404, detail='<div class="toast">Task no longer exists</div>'
        )
    if row[0] not in ("halted", "failed"):
        raise HTTPException(
            status_code=409,
            detail=f'<div class="toast">Cannot retry task in status {row[0]}</div>',
        )

    await kqueue.update(task_id, status="queued", halt_reason=None)
    # Canonical state-transition event: queue_list partial swaps on sse:task.queued.
    await ledger.audit(
        "task.queued",
        task_id=task_id,
        payload={"reason": "user_retry", "actor": "user", "via": "web"},
    )
    return HTMLResponse(
        content='<div class="toast">Task requeued</div>', status_code=200
    )
```

- [ ] **Step 4: Run test to verify it passes**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_task_actions.py -v
```

Expected: 6 PASSED.

- [ ] **Step 5: Commit**

```bash
cd /home/caleb/invoker
git add invoker/web/routes/tasks.py tests/web/test_task_actions.py
git commit -m "feat(web): POST /task/{id}/kill and /retry with CSRF + ledger audit"
```

---

## Task 13: Proposal actions + seed fixtures

**Files:**
- Modify: `/home/caleb/invoker/invoker/web/routes/proposals.py`
- Create: `/home/caleb/invoker/invoker/web/fixtures.py`
- Create: `/home/caleb/invoker/tests/web/test_proposals.py`

- [ ] **Step 1: Write the failing test**

Create `/home/caleb/invoker/tests/web/test_proposals.py`:

```python
"""POST /proposal/{id}/approve|deny — DB mutation + audit + broker."""

from __future__ import annotations

import json
import time
from pathlib import Path

import httpx

from invoker.db.connection import get_db
from invoker.kernel.contract import Budget, Contract
from invoker.kernel.queue import enqueue


async def _seed_proposal(proposal_id: str = "p1") -> None:
    await enqueue(
        Contract(
            id="t1",
            goal="parent",
            tier_ceiling=2,
            budget=Budget(max_usd=0.1, max_turns=1, max_wallclock_s=10),
            handler="noop",
        )
    )
    async with get_db() as db:
        await db.execute(
            "INSERT INTO proposals (id, task_id, tool_name, tool_args_json, "
            "rationale, estimated_usd, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (proposal_id, "t1", "calendar.add", json.dumps({}),
             "test", 0.04, "pending", int(time.time())),
        )


async def _csrf(client: httpx.AsyncClient) -> dict[str, str]:
    r = await client.get("/")
    return {"X-CSRF-Token": r.cookies["invoker_csrf"]}


async def test_approve_marks_approved_and_audits(
    client: httpx.AsyncClient, seeded_root: Path
) -> None:
    await _seed_proposal("p-a")
    headers = await _csrf(client)
    r = await client.post("/proposal/p-a/approve", headers=headers)
    assert r.status_code == 200

    async with get_db() as db:
        async with db.execute(
            "SELECT status, resolved_at FROM proposals WHERE id=?", ("p-a",)
        ) as cur:
            row = await cur.fetchone()
    assert row[0] == "approved"
    assert row[1] is not None

    async with get_db() as db:
        async with db.execute(
            "SELECT event_type, payload_json FROM events WHERE event_type LIKE 'proposal.%'"
        ) as cur:
            rows = await cur.fetchall()
    event_types = [r[0] for r in rows]
    assert "proposal.resolved" in event_types
    # Resolution recorded in payload, not event name.
    import json as _json
    payloads = [_json.loads(r[1]) for r in rows]
    assert any(p.get("resolution") == "approved" for p in payloads)


async def test_deny_marks_denied(
    client: httpx.AsyncClient, seeded_root: Path
) -> None:
    await _seed_proposal("p-d")
    headers = await _csrf(client)
    r = await client.post("/proposal/p-d/deny", headers=headers)
    assert r.status_code == 200

    async with get_db() as db:
        async with db.execute(
            "SELECT status FROM proposals WHERE id=?", ("p-d",)
        ) as cur:
            row = await cur.fetchone()
    assert row[0] == "denied"


async def test_approve_already_resolved_returns_409(
    client: httpx.AsyncClient, seeded_root: Path
) -> None:
    await _seed_proposal("p-r")
    headers = await _csrf(client)
    await client.post("/proposal/p-r/approve", headers=headers)
    r = await client.post("/proposal/p-r/approve", headers=headers)
    assert r.status_code == 409


async def test_approve_unknown_returns_404(
    client: httpx.AsyncClient, seeded_root: Path
) -> None:
    headers = await _csrf(client)
    r = await client.post("/proposal/nope/approve", headers=headers)
    assert r.status_code == 404


async def test_seed_fixtures_inserts_proposals(seeded_root: Path) -> None:
    from invoker.web.fixtures import seed_proposals

    n = await seed_proposals(reset=True)
    assert n >= 5

    async with get_db() as db:
        async with db.execute(
            "SELECT COUNT(*) FROM proposals WHERE status='pending'"
        ) as cur:
            count = (await cur.fetchone())[0]
    assert count == n


async def test_seed_fixtures_reset_clears_previous(seeded_root: Path) -> None:
    from invoker.web.fixtures import seed_proposals

    n1 = await seed_proposals(reset=True)
    n2 = await seed_proposals(reset=True)

    async with get_db() as db:
        async with db.execute(
            "SELECT COUNT(*) FROM proposals WHERE status='pending'"
        ) as cur:
            count = (await cur.fetchone())[0]
    assert count == n2
    assert n1 == n2
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_proposals.py -v
```

Expected: FAIL — proposal routes and `fixtures.py` don't exist.

- [ ] **Step 3: Implement proposals.py**

Replace `/home/caleb/invoker/invoker/web/routes/proposals.py`:

```python
"""Approve / Deny proposal actions."""

from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse

from invoker.db.connection import get_db
from invoker.kernel import ledger
from invoker.web.deps import verify_csrf

router = APIRouter()


async def _resolve(proposal_id: str, new_status: str) -> str:
    """Atomically transition pending → approved|denied. Returns old status."""
    async with get_db() as db:
        await db.execute("BEGIN IMMEDIATE")
        try:
            async with db.execute(
                "SELECT status FROM proposals WHERE id=?", (proposal_id,)
            ) as cur:
                row = await cur.fetchone()
            if row is None:
                await db.execute("ROLLBACK")
                raise HTTPException(
                    status_code=404,
                    detail='<div class="toast">Proposal not found</div>',
                )
            current = row[0]
            if current != "pending":
                await db.execute("ROLLBACK")
                raise HTTPException(
                    status_code=409,
                    detail=f'<div class="toast">Already {current}</div>',
                )
            await db.execute(
                "UPDATE proposals SET status=?, resolved_at=? WHERE id=?",
                (new_status, int(time.time()), proposal_id),
            )
            await db.execute("COMMIT")
            return current
        except HTTPException:
            raise
        except Exception:
            await db.execute("ROLLBACK")
            raise


@router.post("/proposal/{proposal_id}/approve", response_class=HTMLResponse)
async def approve(
    request: Request, proposal_id: str, _: None = Depends(verify_csrf)
) -> HTMLResponse:
    await _resolve(proposal_id, "approved")
    # Emit the canonical resolution event so proposal_list partial can swap.
    await ledger.audit(
        "proposal.resolved",
        task_id=None,
        payload={"proposal_id": proposal_id, "resolution": "approved", "actor": "user"},
    )
    return HTMLResponse(
        content='<div class="toast">Approved</div>', status_code=200
    )


@router.post("/proposal/{proposal_id}/deny", response_class=HTMLResponse)
async def deny(
    request: Request, proposal_id: str, _: None = Depends(verify_csrf)
) -> HTMLResponse:
    await _resolve(proposal_id, "denied")
    await ledger.audit(
        "proposal.resolved",
        task_id=None,
        payload={"proposal_id": proposal_id, "resolution": "denied", "actor": "user"},
    )
    return HTMLResponse(
        content='<div class="toast">Denied</div>', status_code=200
    )
```

- [ ] **Step 4: Implement fixtures.py**

Create `/home/caleb/invoker/invoker/web/fixtures.py`:

```python
"""Seed synthetic Tier-2 proposals for the Pending Directives panel.

Used before Plan 3 produces real LLM-driven proposals. Idempotent via the
reset flag.
"""

from __future__ import annotations

import json
import time
import uuid

from invoker.db.connection import get_db
from invoker.kernel.contract import Budget, Contract
from invoker.kernel.queue import enqueue


_FIXTURES = [
    {
        "tool_name": "calendar.add",
        "rationale": "Found explicit meeting request in email thread #8892 — 'sync with Sam Wed 14:00'.",
        "estimated_usd": 0.04,
        "tool_args": {
            "title": "Project Sync with Sam",
            "time": "2026-05-28T14:00:00+10:00",
            "duration_min": 30,
        },
    },
    {
        "tool_name": "email.send",
        "rationale": "Drafted reply to client X (thread #2104) — needs human sign-off before send.",
        "estimated_usd": 0.06,
        "tool_args": {
            "to": "client@example.com",
            "subject": "Re: Q3 timeline",
            "body_preview": "Thanks for the update — confirming the Oct 14 milestone is on track...",
        },
    },
    {
        "tool_name": "http.fetch",
        "rationale": "External API call to refresh price feed for BBC project dashboard.",
        "estimated_usd": 0.0,
        "tool_args": {
            "method": "GET",
            "url": "https://api.example.com/v1/prices?range=7d",
        },
    },
    {
        "tool_name": "db.cleanup",
        "rationale": "Temp tables exceeding 50GB limit. Routine clearance.",
        "estimated_usd": 1.20,
        "tool_args": {"target": "temp_logs_w21", "operation": "DROP"},
    },
    {
        "tool_name": "identity.edit",
        "rationale": "Proposing addition to caleb.md: 'Working on Invoker Plan 2 web UI'.",
        "estimated_usd": 0.0,
        "tool_args": {"file": "identity/caleb.md", "diff": "+ Working on Invoker Plan 2 web UI"},
    },
]


async def _ensure_parent_task() -> str:
    """The synthetic proposals all attach to a single placeholder parent task."""
    parent_id = "synthetic-proposal-parent"
    async with get_db() as db:
        async with db.execute(
            "SELECT id FROM tasks WHERE id=?", (parent_id,)
        ) as cur:
            row = await cur.fetchone()
    if row is None:
        await enqueue(
            Contract(
                id=parent_id,
                goal="(synthetic) parent task for seeded proposals",
                tier_ceiling=2,
                budget=Budget(max_usd=2.0, max_turns=5, max_wallclock_s=300),
                handler="noop",
            )
        )
    return parent_id


async def seed_proposals(*, reset: bool = False) -> int:
    """Insert the synthetic fixtures. Returns the number inserted."""
    parent_id = await _ensure_parent_task()
    now = int(time.time())

    async with get_db() as db:
        if reset:
            await db.execute(
                "DELETE FROM proposals WHERE task_id=? AND status='pending'",
                (parent_id,),
            )
            await db.commit()

        for fx in _FIXTURES:
            pid = f"seed-{uuid.uuid4().hex[:10]}"
            await db.execute(
                "INSERT INTO proposals (id, task_id, tool_name, tool_args_json, "
                "rationale, estimated_usd, status, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    pid,
                    parent_id,
                    fx["tool_name"],
                    json.dumps(fx["tool_args"]),
                    fx["rationale"],
                    fx["estimated_usd"],
                    "pending",
                    now,
                ),
            )
        await db.commit()
    return len(_FIXTURES)
```

- [ ] **Step 5: Run test to verify it passes**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_proposals.py -v
```

Expected: 6 PASSED.

- [ ] **Step 6: Commit**

```bash
cd /home/caleb/invoker
git add invoker/web/routes/proposals.py invoker/web/fixtures.py tests/web/test_proposals.py
git commit -m "feat(web): proposal approve/deny + synthetic fixture seeder"
```

---

## Task 14: Archives route

**Files:**
- Modify: `/home/caleb/invoker/invoker/web/routes/archives.py`
- Create: `/home/caleb/invoker/invoker/web/templates/archives.html`
- Create: `/home/caleb/invoker/tests/web/test_archives.py`

- [ ] **Step 1: Write the failing test**

Create `/home/caleb/invoker/tests/web/test_archives.py`:

```python
"""GET /archives — paginated, filterable table."""

from __future__ import annotations

import time
from pathlib import Path

import httpx

from invoker.kernel.contract import Budget, Contract
from invoker.kernel.queue import enqueue, update


async def _seed_done(n: int, status: str = "done") -> None:
    for i in range(n):
        tid = f"arch-{status}-{i:03d}"
        await enqueue(
            Contract(
                id=tid,
                goal=f"archive goal {i}",
                tier_ceiling=1,
                budget=Budget(max_usd=0.1, max_turns=1, max_wallclock_s=10),
                handler="noop",
            )
        )
        await update(tid, status=status, completed_at=int(time.time()) - (n - i))


async def test_archives_renders_table(
    client: httpx.AsyncClient, seeded_root: Path
) -> None:
    await _seed_done(5)
    r = await client.get("/archives")
    assert r.status_code == 200
    assert "ARCHIVES" in r.text.upper()
    for i in range(5):
        assert f"archive goal {i}" in r.text


async def test_archives_paginates(
    client: httpx.AsyncClient, seeded_root: Path
) -> None:
    await _seed_done(120)
    r1 = await client.get("/archives?limit=50")
    assert r1.status_code == 200
    # Find a 'Next' link with a cursor query param.
    assert "cursor=" in r1.text or "Next" in r1.text


async def test_archives_filter_by_status(
    client: httpx.AsyncClient, seeded_root: Path
) -> None:
    await _seed_done(3, status="done")
    await _seed_done(3, status="halted")
    r = await client.get("/archives?status=halted")
    assert r.status_code == 200
    assert "arch-halted-000" in r.text
    assert "arch-done-000" not in r.text


async def test_archives_returns_fragment_for_htmx(
    client: httpx.AsyncClient, seeded_root: Path
) -> None:
    await _seed_done(3)
    r = await client.get("/archives", headers={"HX-Request": "true"})
    assert r.status_code == 200
    # Fragment response — no <html> / base template
    assert "<html" not in r.text.lower()
    assert "archive goal 0" in r.text
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_archives.py -v
```

Expected: FAIL — stub `archives.py` has no GET route.

- [ ] **Step 3: Implement archives.py**

Replace `/home/caleb/invoker/invoker/web/routes/archives.py`:

```python
"""GET /archives — cursor-paginated, filterable table of done/halted/failed tasks."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from invoker.web import queries
from invoker.web.deps import ensure_csrf_cookie, templates

router = APIRouter()


@router.get("/archives", response_class=HTMLResponse)
async def archives(
    request: Request,
    cursor: int | None = None,
    limit: int = 50,
    status: str | None = None,
    agent: str | None = None,
) -> HTMLResponse:
    limit = max(1, min(limit, 200))
    page = await queries.archive_page(
        cursor=cursor, limit=limit, status=status, agent=agent
    )

    # HTMX requests get the inner table fragment only.
    is_htmx = request.headers.get("HX-Request") == "true"
    tmpl_name = "partials/archive_table.html" if is_htmx else "archives.html"
    response = templates.TemplateResponse(
        request,
        tmpl_name,
        {
            "active": "archives",
            "rows": page["rows"],
            "next_cursor": page["next_cursor"],
            "limit": limit,
            "status_filter": status or "",
            "agent_filter": agent or "",
        },
    )
    ensure_csrf_cookie(request, response)
    return response
```

- [ ] **Step 4: Write the templates**

Create `/home/caleb/invoker/invoker/web/templates/partials/archive_table.html`:

```html
<table class="w-full text-xs">
  <thead class="text-left text-on-surface-variant">
    <tr>
      <th class="label-xs pb-3">TASK ID</th>
      <th class="label-xs pb-3">GOAL</th>
      <th class="label-xs pb-3">STATUS</th>
      <th class="label-xs pb-3">COMPLETED</th>
    </tr>
  </thead>
  <tbody>
    {% for row in rows %}
    <tr class="border-t border-outline-variant/20 hover:bg-white/5">
      <td class="py-2 pr-4"><a href="/task/{{ row.id }}" class="text-primary hover:underline">{{ row.id }}</a></td>
      <td class="py-2 pr-4 truncate max-w-md">{{ row.goal }}</td>
      <td class="py-2 pr-4">
        <span class="label-xs {% if row.status == 'done' %}text-secondary{% elif row.status == 'halted' %}text-error{% else %}text-tertiary{% endif %}">{{ row.status|upper }}</span>
      </td>
      <td class="py-2 pr-4 text-on-surface-variant">{{ row.completed_at }}</td>
    </tr>
    {% else %}
    <tr><td colspan="4" class="py-6 text-center text-on-surface-variant/60 italic">No archived tasks match.</td></tr>
    {% endfor %}
  </tbody>
</table>

{% if next_cursor %}
<div class="mt-6 flex justify-end">
  <a href="/archives?cursor={{ next_cursor }}&limit={{ limit }}{% if status_filter %}&status={{ status_filter }}{% endif %}{% if agent_filter %}&agent={{ agent_filter }}{% endif %}"
     class="btn-arcane label-xs text-primary">NEXT →</a>
</div>
{% endif %}
```

Create `/home/caleb/invoker/invoker/web/templates/archives.html`:

```html
{% extends "base.html" %}
{% block title %}INVOKER// Archives{% endblock %}
{% block content %}
<div class="max-w-[1400px] mx-auto">
  <h1 class="headline text-3xl mb-6">ARCHIVES</h1>

  <form hx-get="/archives" hx-target="#archive-body" hx-trigger="change delay:200ms"
        class="flex gap-4 mb-6 items-end">
    <div>
      <div class="label-xs text-on-surface-variant mb-1">STATUS</div>
      <select name="status" class="bg-surface-container border border-outline-variant/30 rounded px-3 py-2 text-sm text-on-surface">
        <option value="">All</option>
        <option value="done"   {% if status_filter == 'done'   %}selected{% endif %}>Done</option>
        <option value="halted" {% if status_filter == 'halted' %}selected{% endif %}>Halted</option>
        <option value="failed" {% if status_filter == 'failed' %}selected{% endif %}>Failed</option>
      </select>
    </div>
    <div>
      <div class="label-xs text-on-surface-variant mb-1">AGENT (handler)</div>
      <input name="agent" value="{{ agent_filter }}" placeholder="noop, agentic, …" class="bg-surface-container border border-outline-variant/30 rounded px-3 py-2 text-sm text-on-surface">
    </div>
    <input type="hidden" name="limit" value="{{ limit }}">
  </form>

  <div id="archive-body" class="glass-panel ghost-border rounded-lg p-6">
    {% include "partials/archive_table.html" %}
  </div>
</div>
{% endblock %}
```

- [ ] **Step 5: Run test to verify it passes**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_archives.py -v
```

Expected: 4 PASSED.

- [ ] **Step 6: Commit**

```bash
cd /home/caleb/invoker
git add invoker/web/routes/archives.py invoker/web/templates/archives.html invoker/web/templates/partials/archive_table.html tests/web/test_archives.py
git commit -m "feat(web): /archives table with cursor pagination + status/agent filters"
```

---

## Task 15: SSE events endpoint

**Files:**
- Modify: `/home/caleb/invoker/invoker/web/routes/events.py`
- Create: `/home/caleb/invoker/tests/web/test_sse.py`

- [ ] **Step 1: Write the failing test**

Create `/home/caleb/invoker/tests/web/test_sse.py`:

> **Note (corrected from original plan):** `httpx.ASGITransport` buffers
> streaming responses to completion before returning, which deadlocks any
> unbounded SSE generator. The test below uses a real `uvicorn.Server` on
> an ephemeral loopback port and captures the server's event loop so that
> `broker.publish()` lands on the same loop that owns the subscriber queue.

```python
"""GET /events — SSE stream of broker events with HTMX-compatible `event:` framing."""

from __future__ import annotations

import asyncio
import socket
from pathlib import Path

import httpx
import uvicorn

from invoker.web.app import create_app
from invoker.web.broker import EventBroker


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def test_sse_stream_emits_published_events(seeded_root: Path) -> None:
    broker = EventBroker()
    app = create_app(broker=broker)

    server_loop: asyncio.AbstractEventLoop | None = None

    @app.get("/__loop__")
    async def _loop():  # capture the server's loop for cross-loop publish
        nonlocal server_loop
        server_loop = asyncio.get_running_loop()
        return {"ok": True}

    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    serve_task = asyncio.create_task(server.serve())
    # wait for startup
    for _ in range(50):
        if server.started:
            break
        await asyncio.sleep(0.02)

    try:
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}", timeout=2.0) as client:
            await client.get("/__loop__")
            assert server_loop is not None

            async def publish_on_server_loop(event: dict) -> None:
                fut = asyncio.run_coroutine_threadsafe(broker.publish(event), server_loop)
                await asyncio.wrap_future(fut)

            async def publish_later() -> None:
                await asyncio.sleep(0.05)
                await publish_on_server_loop({"event_type": "task.started", "task_id": "t1", "payload": {}})
                await asyncio.sleep(0.02)
                await publish_on_server_loop({"event_type": "task.done", "task_id": "t1", "payload": {}})

            publisher = asyncio.create_task(publish_later())
            received_event_lines: list[str] = []
            async with client.stream("GET", "/events") as resp:
                assert resp.status_code == 200
                assert resp.headers["content-type"].startswith("text/event-stream")
                async for line in resp.aiter_lines():
                    if line.startswith("event:"):
                        received_event_lines.append(line.strip())
                    if len(received_event_lines) >= 2:
                        break

            await publisher
            assert "event: task.started" in received_event_lines
            assert "event: task.done" in received_event_lines
    finally:
        server.should_exit = True
        await serve_task
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_sse.py -v
```

Expected: FAIL — stub `events.py` has no SSE route.

- [ ] **Step 3: Implement events.py**

Replace `/home/caleb/invoker/invoker/web/routes/events.py`:

```python
"""GET /events — SSE stream of broker events.

HTMX SSE expects the `event:` field to name the swap trigger
(e.g. `event: task.started`). We use the event_type from the broker
payload as the event name; the data line carries the full JSON event.
"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Request
from sse_starlette.sse import EventSourceResponse

from invoker.web.broker import EventBroker
from invoker.web.deps import get_broker

router = APIRouter()


@router.get("/events")
async def sse(request: Request, broker: EventBroker = Depends(get_broker)) -> EventSourceResponse:
    async def event_stream():
        async for event in broker.subscribe():
            if await request.is_disconnected():
                return
            yield {
                "event": event.get("event_type", "message"),
                "data": json.dumps(event),
            }

    return EventSourceResponse(event_stream(), ping=15)
```

- [ ] **Step 4: Run test to verify it passes**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_sse.py -v
```

Expected: 1 PASSED.

- [ ] **Step 5: Commit**

```bash
cd /home/caleb/invoker
git add invoker/web/routes/events.py tests/web/test_sse.py
git commit -m "feat(web): /events SSE endpoint with HTMX-named event framing"
```

---

## Task 16: Global STOP endpoint

**Files:**
- Modify: `/home/caleb/invoker/invoker/web/routes/system.py`
- Create: `/home/caleb/invoker/tests/web/test_system_kill.py`

- [ ] **Step 1: Write the failing test**

Create `/home/caleb/invoker/tests/web/test_system_kill.py`:

```python
"""POST /system/kill — writes STOP file, audits, emits SSE."""

from __future__ import annotations

from pathlib import Path

import httpx

from invoker import config as _config


async def _csrf(client: httpx.AsyncClient) -> dict[str, str]:
    r = await client.get("/")
    return {"X-CSRF-Token": r.cookies["invoker_csrf"]}


async def test_system_kill_writes_stop_file(
    client: httpx.AsyncClient, seeded_root: Path
) -> None:
    headers = await _csrf(client)
    assert not _config.STOP_FILE.exists()

    r = await client.post("/system/kill", headers=headers)
    assert r.status_code == 200
    assert _config.STOP_FILE.exists()
    # Returned a toast/banner fragment.
    assert "halt" in r.text.lower() or "stop" in r.text.lower()


async def test_system_kill_audits_event(
    client: httpx.AsyncClient, seeded_root: Path
) -> None:
    from invoker.db.connection import get_db

    headers = await _csrf(client)
    await client.post("/system/kill", headers=headers)

    async with get_db() as db:
        async with db.execute(
            "SELECT event_type FROM events WHERE event_type='system.kill'"
        ) as cur:
            rows = await cur.fetchall()
    assert len(rows) >= 1


async def test_system_kill_requires_csrf(
    client: httpx.AsyncClient, seeded_root: Path
) -> None:
    r = await client.post("/system/kill")
    assert r.status_code == 403
    # The kernel must not have written the STOP file.
    assert not _config.STOP_FILE.exists()
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_system_kill.py -v
```

Expected: FAIL — stub `system.py` returns 404.

- [ ] **Step 3: Implement system.py**

Replace `/home/caleb/invoker/invoker/web/routes/system.py`:

```python
"""POST /system/kill — touch ~/invoker/STOP to halt the daemon."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from invoker import config as _config
from invoker.kernel import ledger
from invoker.web.deps import verify_csrf

router = APIRouter()


@router.post("/system/kill", response_class=HTMLResponse)
async def kill_system(
    request: Request, _: None = Depends(verify_csrf)
) -> HTMLResponse:
    _config.STOP_FILE.parent.mkdir(parents=True, exist_ok=True)
    _config.STOP_FILE.touch()
    await ledger.audit(
        "system.kill",
        task_id=None,
        payload={"actor": "user", "via": "web"},
    )
    banner = (
        '<div class="w-full bg-error-container/20 border-b border-error/30 py-2 '
        'px-10 flex items-center justify-center gap-4">'
        '<span class="label-xs text-error">DAEMON HALTING — kill switch tripped</span>'
        "</div>"
    )
    return HTMLResponse(content=banner, status_code=200)
```

- [ ] **Step 4: Run test to verify it passes**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_system_kill.py -v
```

Expected: 3 PASSED.

- [ ] **Step 5: Commit**

```bash
cd /home/caleb/invoker
git add invoker/web/routes/system.py tests/web/test_system_kill.py
git commit -m "feat(web): global /system/kill writes STOP file + audits + returns banner"
```

---

## Task 17: Wire FastAPI into invokerd + `seed` subcommand

**Files:**
- Modify: `/home/caleb/invoker/invoker/daemon.py`
- Modify: `/home/caleb/invoker/CLAUDE.md`
- Create: `/home/caleb/invoker/tests/web/test_daemon_integration.py`

- [ ] **Step 1: Write the failing test**

Create `/home/caleb/invoker/tests/web/test_daemon_integration.py`:

```python
"""End-to-end: invokerd starts, HTTP works, STOP file shuts it down within 1.5s."""

from __future__ import annotations

import asyncio
import os
import sys
import time
from pathlib import Path

import httpx
import pytest


async def _wait_for_http(url: str, timeout_s: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            async with httpx.AsyncClient(timeout=0.5) as c:
                r = await c.get(url)
            if r.status_code == 200:
                return True
        except Exception:
            pass
        await asyncio.sleep(0.1)
    return False


@pytest.mark.skipif(
    sys.platform == "win32", reason="subprocess + signal test is POSIX-only"
)
async def test_daemon_serves_http_and_halts_on_stop_file(
    invoker_root: Path,
) -> None:
    # Seed config so guardrails/ledger reload doesn't error.
    (invoker_root / "etc" / "guardrails.toml").write_text(
        '[tiers.0]\ndefault_policy="allow"\ntools=[]\n'
        '[tiers.1]\ndefault_policy="allow"\ntools=[]\n'
        '[tiers.2]\ndefault_policy="propose"\ntools=[]\n'
        '[tiers.3]\ndefault_policy="block"\ntools=[]\n'
        '[thresholds]\ntier3_usd_per_call=0.5\n'
        '[unknown_tool_policy]\ndefault_tier=3\n',
        encoding="utf-8",
    )
    (invoker_root / "etc" / "budgets.toml").write_text(
        "[caps]\n[rate_limits]\n[pricing]\n", encoding="utf-8"
    )

    # Use a non-default port so we don't collide with a real running daemon.
    env = os.environ.copy()
    env["INVOKER_ROOT"] = str(invoker_root)
    env["INVOKER_WEB_PORT"] = "5599"

    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "invoker.daemon",
        env=env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )

    try:
        # Wait for /
        ok = await _wait_for_http("http://127.0.0.1:5599/")
        assert ok, "daemon did not serve HTTP within 5s"

        # Touch STOP and time the shutdown.
        stop_file = invoker_root / "STOP"
        start = time.monotonic()
        stop_file.touch()

        try:
            await asyncio.wait_for(proc.wait(), timeout=2.0)
        except TimeoutError:
            proc.kill()
            await proc.wait()
            pytest.fail("daemon did not halt within 2s of STOP file touch")

        elapsed_ms = (time.monotonic() - start) * 1000
        assert elapsed_ms < 1500, f"halt took {elapsed_ms:.0f}ms"

    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_daemon_integration.py -v
```

Expected: FAIL — daemon doesn't yet serve HTTP.

- [ ] **Step 3: Modify daemon.py**

Replace `/home/caleb/invoker/invoker/daemon.py` entirely:

```python
"""invokerd — the autonomous daemon entry point.

Plan 2: also serves a FastAPI control centre on 127.0.0.1:5577 (or
$INVOKER_WEB_PORT). The web app is part of the same asyncio loop;
touching ~/invoker/STOP halts both scheduler tasks and uvicorn.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import signal
import sys
import time

import uvicorn

from invoker.db.connection import get_db
from invoker.db.migrations import apply_schema
from invoker.kernel import guardrails, journal, ledger, registry
from invoker.kernel.orchestrator import run as orchestrator_run
from invoker.kernel.scheduler import heartbeat, kill_switch_ticker


def _setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )


async def _recover_orphans() -> None:
    async with get_db() as db:
        async with db.execute(
            "SELECT id FROM tasks WHERE status IN ('executing', 'planning')"
        ) as cur:
            orphans = [r[0] for r in await cur.fetchall()]
        for tid in orphans:
            await db.execute(
                "UPDATE tasks SET status='halted', halt_reason='daemon_restart', "
                "completed_at=? WHERE id=?",
                (int(time.time()), tid),
            )
        if orphans:
            await db.commit()
    for tid in orphans:
        await ledger.audit("daemon.recovered_orphan", task_id=tid, payload={})
        await journal.append(tid, "HALTED — daemon restarted; task abandoned mid-execution")


async def _run_uvicorn(stop: asyncio.Event, port: int) -> None:
    """Run uvicorn inside the daemon's event loop. Shuts down when `stop` is set."""
    from invoker.web.app import create_app
    from invoker.web.broker import EventBroker

    broker = EventBroker()

    async def broker_listener(event: dict) -> None:
        await broker.publish(event)

    ledger.subscribe(broker_listener)

    app = create_app(broker=broker)
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_level="info",
        access_log=False,
        lifespan="off",
    )
    server = uvicorn.Server(config)
    server.install_signal_handlers = lambda: None  # we own signals

    async def watch_stop() -> None:
        await stop.wait()
        server.should_exit = True

    try:
        await asyncio.gather(server.serve(), watch_stop())
    finally:
        ledger.unsubscribe(broker_listener)


async def _async_main(*, web_port: int) -> int:
    logger = logging.getLogger("invoker.daemon")
    logger.info("invokerd starting (web on 127.0.0.1:%d)", web_port)

    await apply_schema()
    guardrails.reload()
    ledger.reload()
    await registry.load_all()
    await _recover_orphans()

    stop = asyncio.Event()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    await ledger.audit("daemon.started", task_id=None, payload={"web_port": web_port})

    try:
        async with asyncio.TaskGroup() as tg:
            tg.create_task(kill_switch_ticker(stop), name="kill-switch")
            tg.create_task(heartbeat(stop), name="heartbeat")
            tg.create_task(orchestrator_run(stop), name="orchestrator")
            tg.create_task(_run_uvicorn(stop, web_port), name="web")
    except* asyncio.CancelledError:
        pass

    await ledger.audit("daemon.stopped", task_id=None, payload={})
    logger.info("invokerd stopped")
    return 0


async def _seed_subcommand() -> int:
    """Insert the synthetic Tier-2 proposals into the live DB."""
    await apply_schema()
    guardrails.reload()
    ledger.reload()
    from invoker.web.fixtures import seed_proposals

    n = await seed_proposals(reset=True)
    print(f"seeded {n} proposals")
    return 0


def main() -> int:
    _setup_logging()
    parser = argparse.ArgumentParser(prog="invokerd")
    parser.add_argument("subcommand", nargs="?", default="run")
    args = parser.parse_args()

    try:
        if args.subcommand == "run":
            port = int(os.environ.get("INVOKER_WEB_PORT", "5577"))
            return asyncio.run(_async_main(web_port=port))
        if args.subcommand == "seed":
            return asyncio.run(_seed_subcommand())
        print(f"unknown subcommand: {args.subcommand}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Update CLAUDE.md note**

Edit `/home/caleb/invoker/CLAUDE.md`. Replace the `## Run` block (lines that mention `uv run invokerd`) with:

```markdown
## Run
- Tests: `uv run pytest` (always green before commit)
- Daemon foreground: `uv run invokerd` — web UI at http://127.0.0.1:5577
- Daemon as service: `systemctl --user start invokerd`
- Seed synthetic Tier-2 proposals: `uv run invokerd seed`
- Halt: `touch ~/invoker/STOP` or click GLOBAL STOP in the web UI
```

- [ ] **Step 5: Run test to verify it passes**

Run:

```bash
cd /home/caleb/invoker && uv run pytest tests/web/test_daemon_integration.py -v
```

Expected: 1 PASSED.

- [ ] **Step 6: Manual smoke**

Run:

```bash
cd /home/caleb/invoker && uv run invokerd seed
```

Expected: prints `seeded 5 proposals`.

Then in another shell:

```bash
cd /home/caleb/invoker && uv run invokerd
```

Expected: starts; `curl http://127.0.0.1:5577/` returns HTML containing `INVOKER//`. `touch ~/invoker/STOP` halts it cleanly.

After confirming, `rm ~/invoker/STOP` so the next start is clean.

- [ ] **Step 7: Commit**

```bash
cd /home/caleb/invoker
git add invoker/daemon.py CLAUDE.md tests/web/test_daemon_integration.py
git commit -m "feat(daemon): mount FastAPI inside invokerd; add 'seed' subcommand"
```

---

## Task 18: Visual polish + final integration sweep

**Files:**
- Possibly minor edits to: `invoker/web/templates/*.html`, `invoker/web/static/css/invoker.css`

- [ ] **Step 1: Run the full test suite**

```bash
cd /home/caleb/invoker && uv run pytest -q
```

Expected: ALL tests pass — Plan 1 + Plan 2. Approximate count: ~80 tests. Suite runtime: <5s.

- [ ] **Step 2: Run ruff**

```bash
cd /home/caleb/invoker && uv run ruff check . && uv run ruff format --check .
```

Expected: no lint or format violations.

- [ ] **Step 3: Manual visual review**

Boot the daemon and open the browser:

```bash
cd /home/caleb/invoker && uv run invokerd seed && uv run invokerd
```

Open `http://127.0.0.1:5577/` in Chromium/Firefox. Open `dashboard1/screen.png` in an image viewer side-by-side. Verify:

- Three columns are present and visually balanced.
- Trinity orbs (Exort/Quas/Wex) render at the bottom-left area with their respective glows (tertiary/secondary/primary).
- Pending Directives panel shows the 5 seeded proposals with rationale + Approve/Deny buttons.
- Health, Cost, Queue, Recent panels populated on the right.
- JetBrains Mono is the body font; Sora is the headline font; nothing falls back to default sans-serif.
- Heartbeat dot in the DAEMON CORE panel is animating.
- The alert banner row is empty (no current banner) but the slot is present.

Then click an Approve / Deny button: the card swaps out (HTMX OOB), no full-page reload. Open a second tab on `/` and click Approve in the first — within ~1s the second tab updates via SSE.

Click GLOBAL STOP. Confirm prompt. Banner appears; SSE drops; daemon exits within ~1s.

Note any visual discrepancies that materially diverge from the mockup (text overflow, broken spacing, missing colours). Fix inline by editing `invoker.css` or the partial templates. Re-run tests after each fix:

```bash
cd /home/caleb/invoker && uv run pytest -q
```

- [ ] **Step 4: Open task detail and Archives**

While the daemon is running, visit `http://127.0.0.1:5577/task/synthetic-proposal-parent` — confirm the contract block, journal placeholder (likely empty for this synthetic task), and Costs panel render.

Visit `http://127.0.0.1:5577/archives` — confirm the table shell renders (likely empty if no tasks completed yet during the smoke session). Submit the status filter form; confirm the table area updates without a full page reload.

- [ ] **Step 5: Final commit (only if polish edits were made)**

```bash
cd /home/caleb/invoker
git status
# Only commit if there are unstaged changes:
git add invoker/web
git commit -m "polish(web): visual tweaks to align dashboard with Stitch mockups"
```

If nothing changed in Step 3-4, skip this commit — Task 18 is purely verification.

- [ ] **Step 6: Tag the milestone**

```bash
cd /home/caleb/invoker
git tag invoker-plan-02-shipped -m "Plan 2 shipped: web control centre at 127.0.0.1:5577"
git tag -l invoker-plan-*
```

Expected: lists `invoker-plan-01-shipped` (from Plan 1) and the new `invoker-plan-02-shipped`.

---

## Plan 2 Complete — What You Now Have

A running `invokerd` daemon that ALSO serves a local web control centre:

- `http://127.0.0.1:5577/` — three-column dashboard with Trinity orbs (Exort=Scheduler / Quas=Ledger / Wex=Orchestrator), live active task, Pending Directives proposal panel, Health/Cost/Queue/Recent on the right.
- `http://127.0.0.1:5577/task/<id>` — contract, journal tail (last 200 lines), cost breakdown, Kill + Retry buttons.
- `http://127.0.0.1:5577/archives` — paginated/filterable table of done/halted/failed tasks.
- Live updates via SSE — task transitions, proposal resolutions, and cost ticks propagate to every open tab within 1s.
- CSRF-protected mutating endpoints (Kill, Retry, Approve, Deny, System Kill).
- `uv run invokerd seed` populates 5 synthetic Tier-2 proposals for testing.
- GLOBAL STOP button writes `~/invoker/STOP`; the existing Plan 1 kill switch trips; daemon halts within ~1s.
- All Plan 1 invariants preserved: kernel never imports web; one-top-level-task; <1.5s kill-switch SLA.
- ~40 new tests; combined Plan 1 + Plan 2 suite runs in <5s.

**What this plan does NOT yet do:**
- Any LLM calls (Plan 3 introduces Claude Agent SDK + real Tier-2 proposal generation).
- Dedicated `/health` and `/agents` pages (deferred; nav links greyed-out).
- Local Tailwind build (CDN for now).
- Browser-based E2E with Playwright (deferred).
- Phase 1 retrofit (Plan 5).

**Next plan:** `2026-05-2X-invoker-03-agent-sdk-and-morning-brief.md` — wire Claude Agent SDK into the orchestrator, generate real Tier-2 proposals, build the morning-brief agent. Drafted after Plan 2 ships and you've used it for a week.
