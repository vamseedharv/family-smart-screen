# ADR-028: Phase 1 technical clarifications (QA TRACEABILITY §4: A-2, A-3, A-6, A-8, A-10, A-11, A-12, A-13, A-15)
Date: 2026-12-10 · Status: Accepted · Deciders: solution-architect (+ product-owner for A-11, qa-engineer consulted)
Amends: ADR-005, ADR-006, ADR-009, ADR-011, ADR-014, ADR-017, ADR-018 · Contract: **no change** to `openapi.yaml` 0.2.1; `websocket-events.md` gains clarifying notes only (v0.2.2). Every status code below already exists in the frozen contract. `Problem.code` is a pattern, not an enum, so the two codes named here that the contract does not spell out (`auth.forbidden` for a wrong caller type, `request.too_large` for an oversized JSON body) are not contract changes; they are fixed here so tests can assert them.

## Context
QA's traceability matrix (`docs/qa/TRACEABILITY.md` §4) found P1 acceptance criteria that cannot be tested black-box as written, because an order, a string or a behaviour was left open. Tests must encode one answer, so the answer is fixed here. None of these needs a new endpoint, field or event, so the frozen contract stays unchanged (CLAUDE.md rule 3).

## Decisions

### D1 (A-10): order of request checks
Every HTTP request and WebSocket upgrade is checked in this order; the **first** failing check answers and nothing after it runs:

| # | Check | Status / `code` | Where |
|---|---|---|---|
| 1 | Peer identity from the TCP socket only (no proxy headers) | (no response) | uvicorn `--no-proxy-headers` |
| 2 | `Host` in the configured allow-list | 400 `request.bad_host` | ASGI middleware |
| 3 | `Origin` (REST state-changing: or `Referer`) in the configured constant allow-list; on `/internal/voice` any `Origin` | 403 `request.bad_origin` | ASGI middleware |
| 4 | Route exists / method allowed | 404 / 405 | router |
| 5 | Authentication and authorisation (the route's single scheme) | 401 `auth.required` / 403 `auth.forbidden` | first route dependency |
| 6 | `Content-Type` is a declared media type | 415 `request.unsupported_media_type` | second route dependency |
| 7 | Body size (`Content-Length` first, then while streaming) | 413 `request.too_large` | third route dependency / receive wrapper |
| 8 | Body parse and schema (`extra="forbid"`) | 422 `validation.failed` | FastAPI/Pydantic |

So QA's assumption **Host 400 > Origin 403 > auth 401/403 > 415 > 413 > 422** is confirmed. Rationale: an unauthenticated caller learns nothing about media types, limits or schemas, and the body is never read before authentication succeeds (so the size guard costs nothing for rejected callers). Public operations (`GET /health`, `GET`/`POST /admin/session`) pass step 5 trivially, so `text/plain` to `POST /admin/session` still gets 415 (DF-22).
WebSocket upgrades: 2 → 3 → kiosk/admin auth (403) → client cap (403 `ws.too_many_clients`, D7). The cap is checked after auth so an unauthenticated peer cannot probe the client count.
This replaces the informal numbering in ADR-017 "Decision" items 5, 7 and 8, which listed the controls, not their evaluation order.

### D2 (A-12): canonical Content-Security-Policy
Every response (SPA, `/api`, `/media`, errors) carries exactly:
```
Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob: data:; media-src 'self' blob:; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'
```
- **No `'unsafe-inline'`** anywhere (risk R-A15 closed). Verified at scaffold: the Vite 8 production build of the React 19 + Tailwind 4 + Motion shell emits only same-origin `<script type="module" src>` and `<link rel="stylesheet">` files and no inline `<script>`, `<style>` or `style=` attribute. React and Motion set styles through the CSSOM (`element.style`), which CSP `style-src` does not restrict.
- Guard rails (enforced): `frontend` `npm run test:dist` fails on any inline script, `<style>` element, `style=` attribute, `data:` font or `/dev/sim` reference in `frontend/dist`; Vite `assetsInlineLimit: 0`; ESLint forbids Motion's `<AnimatePresence mode="popLayout">`, which injects a `<style>` element at runtime. A runtime need for inline styles requires an amendment here (nonce-based, never `'unsafe-inline'` for scripts).
- `connect-src 'self'` covers same-origin `ws://` in Chromium (CSP Level 3).
- Widening (`frame-src`, `script-src` host lists) happens only per enabled integration, in that integration's ADR amendment (ADR-011, ADR-019).
- QA asserts directive by directive (order-insensitive), and that no other CSP header is present.
- The Vite dev server (`localhost:5173`) is not covered; E2E runs against the built SPA served by the backend (TEST-PLAN §2).

### D3 (A-15): the 9th `/ws` client
The handshake is refused **at HTTP level before the upgrade**: status **403** with an `application/problem+json` body whose `code` is `ws.too_many_clients`, sent with the ASGI `websocket.http.response` extension (Starlette `WebSocket.send_denial_response`, supported by uvicorn). There is no WebSocket close frame or close reason, because the connection is never upgraded. Host/Origin/auth refusals on `/ws` use the same mechanism with their own codes (400 `request.bad_host`, 403 `request.bad_origin`, 403 `auth.forbidden`). Browsers cannot read denial bodies; the kiosk treats any failed handshake as "reconnect with backoff". Tests assert the status and, where the client library exposes it (Starlette `TestClient` raises `WebSocketDenialResponse` with status and body), the body `code`.

### D4 (A-2): `ui.activity` above 1 per 10 s
- The **first** `ui.activity` from a client is accepted, and then at most one every 10 s per client (fixed window from the last **accepted** frame).
- Extra frames inside the window are **dropped silently**: no inactivity-timer reset, no reply, log at DEBUG only (at most one WARNING per client per minute), and they do **not** count toward the "20 invalid frames per minute → close 1008" rule, because they are valid frames from a well-behaved but eager client.
- Observable test: frames at t0 (accepted), t0+5 s (dropped: `ModeState.inactivity_deadline` unchanged) and t0+11 s (accepted: deadline moves); after 50 extra frames the socket is still open.

### D5 (A-3): testing `reminder_alert` in P1
**No new dev hook.** P1 covers the alert rules (priority, `cycleMode` 409 while alerting, exemption from the inactivity timer, push/pop) with backend-engineer's in-process tests: unit tests on `ModeManager` plus in-package integration tests that call `ModeManager.enter_alert()` through `app.state` and then assert over REST (`POST /mode/cycle` → 409, `GET /mode`) and `/ws` (`mode.changed` ordering) with `TestClient`. The `ReminderAlert` placeholder screen is covered by frontend Vitest tests that feed a mocked `mode.changed` to `reminder_alert`. **E2E coverage starts in P3**, when a real reminder (US-024) can be created and fired by advancing `simClock`. Reason: a "force alert" hook would be a new `x-dev-only` operation (contract change and SEC-21 surface) for a state that P3 reaches naturally; product-owner accepts unit-level coverage in P1. QA marks these rows "Automated (in-process) P1, E2E P3".

### D6 (A-6): `night_settings` seed and the `photo_brightness` unit
- **Revision 0001 inserts the default row** (ARCHITECTURE §4.5): `enabled=1, start_time='22:00', end_time='06:00', photo_brightness=0.20, clock_color='amber', dnd_enabled=1, default_snooze_minutes=10, max_snooze_count=3`. Its `downgrade()` drops the table with the row.
- `python -m backend.db.seed` is idempotent for everything it touches and **also** ensures the row: it inserts the defaults only if the table is empty and never updates an existing row. Running `upgrade head` + seed any number of times leaves exactly one row (US-002 idempotency scenario; X11 declined, so the repository enforces one row).
- **`photo_brightness` is a REAL fraction 0.0–1.0** of full brightness (0.20 = 20 %). DB `CHECK (photo_brightness >= 0.0 AND photo_brightness <= 1.0)`; the settings schema and Admin API accept **0.10–0.25** (the product range); the UI shows percent. The US-002 test asserts `0.10 <= photo_brightness <= 0.25`.

### D7 (A-8): integration enable flag
The key is **`integrations.<name>.enabled`** (boolean, default `false`), with `<name>` from `IntegrationName` (`google_photos, google_drive, youtube, spotify, youtube_music, weather, cloud_tts, claude`).
- File layer: `config/settings.yaml` → `integrations: { google_photos: { enabled: true } }`.
- Environment layer (used by tests): `FC_INTEGRATIONS__GOOGLE_PHOTOS__ENABLED=true`.
- DB layer: the same key in `settings`, admin-editable with step-up (contract `x-step-up-keys: 'integrations.*.enabled'`), from P11.
- Setting it for an integration with no approved adapter logs `integration <name> not available` at WARNING, the integration stays `disabled` with `reason: not_approved` (or `not_installed` when approved but the adapter is missing), and startup continues (US-010 F03). QA tests it through the environment variable.

### D8 (A-11): overall health status (confirming product-owner's rule)
`status = "degraded"` if **any** subsystem reports `degraded`, **or** `subsystems.ollama == "absent"`, **or** `db == "error"`; otherwise `"ok"`. `absent` on any other subsystem (unfitted optional hardware such as PIR, light sensor or mic; `voice` before P5) **never** degrades the status. The HTTP status is always 200 while the process can answer. In the mock profile with Ollama not running the expected body is `status: "degraded"`, `subsystems.ollama: "absent"`. Non-loopback callers get only `HealthPublic {status}` with the same value.

### D9 (A-13): `systemd-analyze security` target
The target is **overall exposure ≤ 4.5** for `backend.service` and `voice.service`, as printed by `systemd-analyze security <unit>` **on the device**: Raspberry Pi OS Bookworm ships **systemd 252**. The QA evidence records `systemctl --version` next to each score; the threshold applies to that version. If the device's systemd changes (for example a move to Trixie, systemd 257), the units are re-scored and this target is re-confirmed in an amendment. A CI run on the ubuntu runner (newer systemd, `--offline=true`) is advisory only, never the acceptance measurement. `kiosk.service` and the Ollama drop-in are scored and reported but have no threshold in P1 (Chromium needs a wider sandbox profile).

### D10: gate tooling on Windows dev PCs (amends ADR-015)
- Windows Smart App Control / Application Control on the dev PC blocks unsigned executables and DLLs downloaded at install time: uv-managed Python builds, the `.venv/Scripts/*.exe` console-script launchers and some native extensions (`time_machine`, SQLAlchemy's optional Cython speed-ups, which fall back to pure Python). Therefore:
  - gate and documented commands call tools as modules: `uv run --frozen python -m pytest`, `uv run --frozen python -m mypy` (ruff ships its own binary and works);
  - **`time-machine` is dropped**. Time is injected through a `Clock` port in `backend/app/` (the same port the `simClock` dev hook drives); tests use a fake clock object, never patch the system clock;
  - pytest-socket runs with `--allow-hosts=127.0.0.1,::1` and **without** `--disable-socket`, because asyncio's Windows event loop needs a loopback `socketpair` (TEST-PLAN §3.2 layer 1 is otherwise unchanged: every non-loopback connect fails the test).
- uv on this PC must use a cache outside `AppData\Local` (`UV_CACHE_DIR=$HOME/.cache/uv`) to inspect the Microsoft Store Python 3.13. The gate lines set this; it is harmless on Linux/macOS (it is uv's default location there).

## Consequences
- QA can write every P1 test in TRACEABILITY against a single expected answer. The A-3 rows move to in-process P1 coverage with E2E in P3.
- No contract change and no new attack surface. `websocket-events.md` v0.2.2 carries D3 and D4 as notes.
- Backend implementation notes: auth, content type and body size are ordered route dependencies created by the router factory (auth first); Host and Origin stay in middleware.
- Revisit D2 if an approved integration or a library forces inline styles, and D9 if the OS release changes.

## Amendment 2026-12-13 (P1 review rulings; no contract change)

### D11: `PUT /mode` reason from a kiosk caller (SEC-106)
`ModeChangeRequest.reason` keeps its contract enum (`touch, voice, button, api, admin`, default `api`), so contract-conforming clients never get a 422. The server **records** `touch` whenever a no-PIN kiosk caller supplies `voice`, `button` or `admin`; `api` and `touch` are kept. `voice`, `button`, `inactivity`, `reminder`, `resolved`, `admin_session_ended` and the other server reasons are produced only by the server from the authenticated channel that caused them (voice IPC, GPIO/mock buttons, timers). Rationale: the reason is an audit/UX hint, not an authorisation input; coercion removes spoofing without breaking the frozen contract. The kiosk sends `touch` for user gestures (including the Admin long-press). A future contract version may narrow the enum (needs a new ADR).

### D12: what counts as inactivity-resetting activity
Buttons (physical or mock), `ui.activity` frames (rate-limited per D4), voice commands (P5) and **state-changing** kiosk REST calls (POST/PUT/PATCH/DELETE, applied in the kiosk auth dependency). GET requests never reset the timer: they are reads and polling and would keep a forgotten screen awake. The dev clock hook is not activity. ARCHITECTURE §6.1 rule 6 is amended accordingly. product-owner to align the US-006 note ("any kiosk REST call") with this.

### D13: other P1 rulings
- **`ui.media` before P8**: accepted. It is in the frozen client-frame catalogue, only kiosk sockets may send it (loopback + Origin + `client=kiosk`) and it can only suspend the inactivity timer. P1 acceptance uses the dev hook; the frame path itself is accepted with P8.
- **`-m security` budget**: subprocess-based tests may stay in the security suite while the whole `-m security` run stays < 30 s on the dev PC (measured 3 s on 2026-12-13). Each subprocess test uses a free port, a tmp data dir and a hard timeout. If the budget is exceeded, the slowest subprocess tests move to QA's `tests/integration` and keep the `security` marker there.
- **Fonts**: bundling Noto Sans Tamil/Telugu (`@fontsource`, ADR-013, NFR-12) is deferred to the first story that renders Tamil or Telugu text (P3, member names and reminders). The P1 shell renders English only and loads no remote fonts, so SEC-20 is met. The device image installs no Indic system fonts (`--no-install-recommends`), so system fonts are **not** an acceptable substitute later.
- **Lint suppressions**: the existing line-level `noqa` directives are accepted for P1. From now on every new `noqa` names its rule and a reason; blanket `ruff --add-noqa` runs are not allowed. `B008` for FastAPI `Depends(...)` defaults should be configured once (`flake8-bugbear.extend-immutable-calls`) and the line directives removed in the same change. QA's per-directory `ruff.toml` relaxations (`PT018, E501, PLC0415, PT012, SIM117` in `tests/integration` and `tests/perf`) are accepted: they extend the root config and keep the `S` rules.
- **Starlette TestClient `httpx` deprecation**: add one exact `filterwarnings` entry (`ignore:Using .httpx. with .starlette.testclient. is deprecated:DeprecationWarning`-style, matching the message only) rather than a new dependency now. Re-evaluate `httpx2` when it is stable; it would be a dependency change for backend-engineer.
- **Gates**: `scripts/tests` stays in CI (it needs bash/stub tools and is owned by devops); it is not added to the per-task gates. Vitest `maxWorkers: 2` is accepted.
