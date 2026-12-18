# Traceability Matrix: Phase 1 (US-001 to US-011)
Owner: qa-engineer · Status: Draft v0.2 (2026-12-10; ambiguities resolved, P1 automated tests written) · Source: `docs/backlog/BACKLOG.md` (E-01) · Plan: `docs/qa/TEST-PLAN.md`

## 0. How to read
- **ID**: `T-<story>-F<nn>` for the functional Gherkin scenarios of the story in their order, `T-<story>-S<nn>` for its "Security acceptance criteria" scenarios in their order. One scenario = one ID (parameterised inside one test file where useful).
- **Level**: UNIT (unit test), INT-BE (backend in-package integration, `backend/tests/integration`), SEC (`pytest -m security`, `backend/tests`), INT-QA (cross-process or black-box, `tests/integration`), WS (WS protocol test, QA), E2E (Playwright, `tests/e2e`), PERF (`tests/perf`), STATIC (repo/config assertion test), CI (pipeline scan), DEV (manual on Pi).
- **Owner**: who writes the test. **BE** = backend-engineer, **FE** = frontend-engineer, **QA** = qa-engineer, **DO** = devops-engineer (CI/scripts). "BE+QA" means BE's in-package test plus an independent QA black-box test.
- **Mode**: **A** = fully automated in dev/CI. **H** = hybrid: an automated static or proxy check runs in the gate, but the AC is only proven on the Pi (on-device part is manual). **M** = manual on-device only. **D** = deferred (cannot be exercised in P1; activating phase named).
- **Status** for all rows: **Not written** (no test code exists yet). Statuses move to Written, Passing, Failing, Blocked, Closed as the run proceeds. Test files are flat under `tests/integration/` (`test_us0NN_*.py`, helpers in `qa_support.py`, fixtures in `qa_fixtures.py`) and `tests/e2e/specs/`, `tests/perf/`; the file names in the per-story 'Planned QA files' lines are superseded by these.
- Planned QA files are under `tests/integration/` and `tests/e2e/specs/`, named per story (`test_us001_*.py`, `us003-*.spec.ts`).

## 1. Summary
| Story | Scenarios | Functional | Security | A | H | M | D |
|---|---:|---:|---:|---:|---:|---:|---:|
| US-001 Backend skeleton | 23 | 6 | 17 | 23 | 0 | 0 | 0 |
| US-002 SQLite schema | 9 | 6 | 3 | 8 | 1 | 0 | 0 |
| US-003 Kiosk shell | 8 | 5 | 3 | 8 | 0 | 0 | 0 |
| US-004 WebSocket bus | 13 | 8 | 5 | 13 | 0 | 0 | 0 |
| US-005 Mode state machine | 12 | 9 | 3 | 12 | 0 | 0 | 0 |
| US-006 Inactivity return | 8 | 8 | 0 | 7 | 0 | 0 | 1 |
| US-007 systemd, install | 15 | 7 | 8 | 3 | 10 | 2 | 0 |
| US-008 Kiosk launcher | 8 | 4 | 4 | 1 | 4 | 3 | 0 |
| US-009 Hardware mocks | 8 | 6 | 2 | 8 | 0 | 0 | 0 |
| US-010 Integration guardrail | 7 | 4 | 3 | 6 | 0 | 1 | 0 |
| US-011 Secrets and exposure | 9 | 5 | 4 | 7 | 2 | 0 | 0 |
| **Total** | **120** | **60** | **60** | **96** | **17** | **6** | **1** |

Automated 96 (80 %), hybrid 17 (14 %, each has an automated gate check plus a Pi step), manual on-device only 6 (5 %), deferred 1 (1 %). **Cases that need a Pi to be fully proven: 23 (19 %).** Several automated rows also have a deferred sub-part (marked "sub-part D" in the notes) that activates in P3/P4.

Required-by-name `-m security` tests (US-001 table, 9 rows) map to: route inventory T-001-S04; Host/Origin/CSWSH T-001-S01, S02, T-004-S01..S03, T-011-S04; content-type and size T-001-S05, S06, S09, T-004-S04; no outbound T-010-02, T-001-F06; prod surfaces T-001-S11; bind and secret refusal T-011-S01, S02; log canary T-001-S15; health and PIN minimisation T-001-S14, T-002-S01; repo lint T-007-S07, T-008-S03, T-007-S08.

## 2. Matrix

### US-001: Backend service skeleton with health check, config and logging
Planned QA files: `tests/integration/test_us001_startup.py`, `test_us001_layout.py`, `contract/test_security_headers.py`, `contract/test_trust_boundary.py`, `contract/test_content_limits.py`, `test_log_canary.py`, `security_manifest.yaml`.
Security controls carried: SEC-01, 02, 03, 12 (kiosk part), 16 (contract rule), 18, 19, 20, 21, 22, 32, 37, 40.

| ID | Scenario | Level | Owner | Mode | SEC | Status |
|---|---|---|---|---|---|---|
| T-001-F01 | Backend starts and reports healthy (200 within 10 s, loopback body has version, db "ok", hardware_profile; "degraded" not error when Ollama/GPIO absent) | INT-QA (real subprocess, timed) + INT-BE | QA, BE | A | | Passing (2026-12-13) |
| T-001-F02 | Project layout follows REQ §10 (packages, services stubs, config/ yaml files) | STATIC | QA | A | | Passing (static, run 2026-12-11) |
| T-001-F03 | Settings from settings.yaml with env override (30 to 1 min; value logged once, no secrets) | UNIT | BE | A | | Passing (2026-12-13) |
| T-001-F04 | Invalid configuration fails fast (bad YAML, unknown hardware profile: non-zero exit within 5 s, log names file and key) | INT-QA (subprocess, parametrised) | QA | A | | Passing (2026-12-13) |
| T-001-F05 | Logs go to stdout/stderr as structured lines; no PIN, token or .env value | INT-BE | BE | A | SEC-22 | Passing (2026-12-13) |
| T-001-F06 | @offline: starts with no internet and no Ollama, 0 outbound attempts at startup | INT-BE (`-m offline`) + INT-QA (psutil) | BE, QA | A | SEC-25 | Passing (2026-12-13) |
| T-001-S01 | Forged Host header rejected (400, every method/path incl. health) | SEC + INT-QA matrix | BE+QA | A | SEC-01a | Passing (2026-12-13) |
| T-001-S02 | DNS-rebinding shape from loopback rejected (400); allow-list from config, not request | SEC + INT-QA | BE+QA | A | SEC-01c, e | Passing (2026-12-13) |
| T-001-S03 | State-changing request without allowed Origin/Referer returns 403 (POST, PUT, PATCH, DELETE; every mutating operation from the contract) | SEC + INT-QA (spec-generated) | BE+QA | A | SEC-01c, SEC-12 | Passing (2026-12-13) |
| T-001-S04 | Default-deny route inventory: every route and WS endpoint has a scheme, startup refused otherwise, inventory matches openapi.yaml, 401/403 without credentials, only the listed routes are public | SEC + INT-QA (spec-diff both directions) | BE+QA | A | SEC-02 | Passing (2026-12-13) |
| T-001-S05 | Security suite runs by name: command passes in < 30 s and the 9 named test groups are present; same tests run in the main suite | INT-QA (manifest + timing) | QA | A | SEC-40 | Passing (2026-12-13) |
| T-001-S06 | JSON only: text/plain and x-www-form-urlencoded give 415 on every JSON operation; multipart only where declared | SEC + INT-QA (spec-generated) | BE+QA | A | SEC-12 | Passing (2026-12-13) |
| T-001-S07 | No CORS: request with Origin evil.test gets no Access-Control-Allow-Origin (also preflight OPTIONS) | INT-QA | QA | A | SEC-12 | Passing (2026-12-13) |
| T-001-S08 | Proxy headers ignored: X-Forwarded-For 127.0.0.1 from a non-loopback test peer stays non-loopback (ASGI scope peer); also Forwarded | INT-QA (in-process ASGI client with forged peer) | QA | A | SEC-03 | Passing (2026-12-13) |
| T-001-S09 | Size limit: JSON body > 64 KB returns 413 (boundary: 65,536 accepted, 65,537 rejected; use 66,560 for the named test) | SEC + INT-QA | BE+QA | A | SEC-18 | Passing (2026-12-13) |
| T-001-S10 | Unknown fields rejected with 422 on every operation with a body | INT-QA (spec-generated) | QA | A | SEC-19 | Passing (2026-12-13) |
| T-001-S11 | Production surfaces: FC_ENV=prod gives 404 for /docs, /redoc, /openapi.json and every x-dev-only route; dev refused with hardware.profile=pi or under systemd (INVOCATION_ID) | SEC + INT-QA | BE+QA | A | SEC-20, 21 | Passing (2026-12-13) |
| T-001-S12 | Security headers: CSP (SEC-20 text), nosniff, Referrer-Policy no-referrer, Permissions-Policy (mic, camera, geolocation, usb, payment), Cache-Control no-store under /api, on every response incl. errors and static | INT-QA | QA | A | SEC-20 | Passing (2026-12-13) |
| T-001-S13 | Errors leak nothing: forced unhandled error gives RFC 9457 problem, no trace, SQL or path | INT-QA + SEC | BE+QA | A | SEC-22 | Passing (2026-12-13) |
| T-001-S14 | Health minimisation: non-loopback peer gets only {"status"}; version, profile, integrations only for loopback/admin | SEC + INT-QA | BE+QA | A | SEC-37 | Passing (2026-12-13) |
| T-001-S15 | Log hygiene: JSON logs; canary PIN, session id, token, .env value never at any level; transcript and reminder title never at INFO+ | SEC + INT-QA | BE+QA | A | SEC-22 | Passing (2026-12-13) |
| T-001-S16 | Contract test: no request schema in openapi.yaml has a filesystem-path field (name or format heuristic: path, file, dir, folder, uri) | INT-QA (spec scan) | QA | A | SEC-16 | Passing (2026-12-13) |
| T-001-S17 | Supply chain: lockfile-only installs; CI fails on pip-audit/npm audit High+, ruff S rules, gitleaks | CI + STATIC (QA checks the config files exist and the commands match) | DO, QA | A | SEC-32, 40 | Passing (2026-12-13) |

### US-002: SQLite schema with every REQ section 6 table
Planned QA files: `tests/integration/test_us002_schema.py` (with `fixtures/req6_schema.yaml`), `test_us002_durability.py`, `test_pin_key_leak.py`.
Security controls carried: SEC-09 (key reservation), SEC-19, SEC-23.

| ID | Scenario | Level | Owner | Mode | SEC | Status |
|---|---|---|---|---|---|---|
| T-002-F01 | Migration creates the exact REQ §6 schema (12 tables, every column by name); independent QA comparison from a transcribed column list in addition to the BE schema test | INT-BE + INT-QA | BE, QA | A | | Passing (2026-12-13) |
| T-002-F02 | Migration is idempotent (second run exit 0, no duplication; also up/down/up and ORM drift per ADR-015) | INT-BE + INT-QA | BE, QA | A | | Passing (2026-12-13) |
| T-002-F03 | Enumerated values constrained (priority, status, repeat_rule rejected; also valid values accepted at the boundary) | INT-BE + INT-QA | BE, QA | A | | Passing (2026-12-13) |
| T-002-F04 | Default night_settings seeded (22:00, 06:00, 10, 3, brightness 10 to 25 %); single row, no duplicate after re-run | INT-BE + INT-QA | BE, QA | A | | Passing (2026-12-13) |
| T-002-F05 | Committed reminder survives SIGKILL and restart (subprocess; Windows uses TerminateProcess) | INT-QA (subprocess) | QA | A | | Passing (2026-12-13) |
| T-002-F06 | Secret columns documented as ciphertext-only (check column comment or schema doc; P1 verifies only the columns exist and the documentation states it) | STATIC | QA | A | SEC-23 | Passing (2026-12-13) |
| T-002-S01 | Reserved PIN keys: admin.pin_* flagged not admin-editable; a dummy value set in the DB never appears in any REST response or WS frame (scan every GET operation and the snapshot) | SEC + INT-QA | BE+QA | A | SEC-09 | Passing (2026-12-13) |
| T-002-S02 | Parameterised SQL only (ruff S608 passes; QA adds a grep test for f-string/format SQL in backend/) | CI + STATIC | BE, QA | A | SEC-19 | Passing (2026-12-13) |
| T-002-S03 | File permissions: data dir 0700, DB/WAL/SHM 0600 as on the Pi (POSIX test skipped on Windows, runs on Linux CI; Pi check in on-device list) | INT-BE (posix) + DEV | BE, QA | H | SEC-23 | Passing (2026-12-13) |

### US-003: React kiosk shell with all 8 mode screens
Planned QA files: `tests/e2e/specs/us003-shell.spec.ts`, `us003-csp-gestures.spec.ts`, `us003-a11y.spec.ts`, `us003-offline-start.spec.ts`.
Security controls carried: SEC-19, SEC-20, SEC-26 (SPA part).

| ID | Scenario | Level | Owner | Mode | SEC | Status |
|---|---|---|---|---|---|---|
| T-003-F01 | Shell structure (React, Vite, Tailwind, Framer Motion; 8 mode dirs; useWebSocket hook) | STATIC (package.json and tree) | QA | A | | Owner test (BE/FE in-package or lint); QA has not re-run it |
| T-003-F02 | Default screen is Photo Frame, full-screen, no scrollbars and cursor hidden (computed cursor none on html, body and every control in all 7 reachable modes, both orientations: BUG-005 regression) (browser chrome part is proven on device in T-008-F01) | E2E | QA | A | | Passing (2026-12-13) |
| T-003-F03 | Each of the 8 modes renders mode name large plus current time, no console error (reminder_alert cannot be reached via the API: FE unit test with mocked snapshot, see A-3) | E2E (7 modes) + UNIT (8) | QA, FE | A | | Passing (2026-12-13) |
| T-003-F04 | Backend unreachable shows full-screen "Starting..." with local time; recovers to live mode within 5 s of the backend becoming available | E2E (QA-controlled backend process) | QA | A | | Passing (2026-12-13) |
| T-003-F05 | Portrait 1080x1920 and landscape 1920x1080: no clipped text, no horizontal scroll (8 modes x 2 viewports) | E2E | QA | A | | Passing (2026-12-13) |
| T-003-S01 | No raw HTML: react/no-danger is an error; no dangerouslySetInnerHTML/innerHTML in src; member name `<b>Amma</b>` displayed literally | CI (lint) + STATIC + UNIT | FE, QA | A | SEC-19 | Owner test (BE/FE in-package or lint); QA has not re-run it |
| T-003-S02 | Strict CSP: every screen renders with zero CSP violations; all fonts incl. Tamil and Telugu load from the app origin (document.fonts plus request log) | E2E (prod-like build served by backend) | QA | A | SEC-20 | Passing (2026-12-13) |
| T-003-S03 | Kiosk gestures disabled: no context menu on right-click or long-press, no text selection, no drag-and-drop on every screen | E2E | QA | A | SEC-26 | Passing (2026-12-13) |

### US-004: WebSocket event bus from backend to kiosk
Planned QA files: `tests/integration/ws/test_us004_*.py`, `tests/perf/test_ws_latency.py`, `tests/e2e/specs/us004-reconnect.spec.ts`.
Security controls carried: SEC-01 (WS part), SEC-02, SEC-18.

| ID | Scenario | Level | Owner | Mode | SEC | Status |
|---|---|---|---|---|---|---|
| T-004-F01 | Event delivered within 200 ms; every frame is a WsEnvelope (v, type, id, seq, boot_id, ts, payload object) | WS + PERF | QA | A | | Passing (2026-12-13) |
| T-004-F02 | Snapshot on connect/reconnect: first frame is state.snapshot with current mode; matches GET /api/v1/state | WS + INT-BE | QA, BE | A | | Passing (2026-12-13) |
| T-004-F03 | Resync: client discards state on new boot_id or lower seq and uses the next snapshot | UNIT (`useWebSocket`) + E2E | FE, QA | A | | Owner test (BE/FE in-package or lint); QA has not re-run it |
| T-004-F04 | Automatic reconnect after backend restart within 5 s of healthy, no page reload, new mode shown | E2E | QA | A | | Passing (2026-12-13) |
| T-004-F05 | Multiple clients both receive the event, same seq and id | WS | QA | A | | Passing (2026-12-13) |
| T-004-F06 | Malformed client messages dropped (non-JSON, unknown type), warning logged, connections stay; > 20 invalid frames in a minute closes only that socket with 1008 | WS | QA | A | | Passing (2026-12-13) |
| T-004-F07 | No commands over the socket: only ui.activity (max 1 per 10 s) and ui.media change state; any other frame (e.g. a mode change attempt) has no effect | WS | QA | A | SEC-02 | Passing (2026-12-13) |
| T-004-F08 | @offline: all of the above with no internet and no Ollama | `-m offline` subset | BE, QA | A | | Passing (2026-12-13) |
| T-004-S01 | Cross-site WS hijack: Origin evil.test on /ws gets 403 | SEC + WS | BE+QA | A | SEC-01b | Passing (2026-12-13) |
| T-004-S02 | Wrong Host on upgrade gets 400 | SEC + WS | BE+QA | A | SEC-01a | Passing (2026-12-13) |
| T-004-S03 | ?client=kiosk from a non-loopback peer gets 403 | SEC + WS (forged ASGI peer) | BE+QA | A | SEC-02 | Passing (2026-12-13) |
| T-004-S04 | Frame > 64 KB closes with 1009 (named test uses 70 KB); 9th concurrent client refused with 403 ws.too_many_clients while 8 stay connected | SEC + WS | BE+QA | A | SEC-18 | Passing (2026-12-13) |
| T-004-S05 | Missing Origin on upgrade gets 403 | SEC + WS | BE+QA | A | SEC-01b | Passing (2026-12-13) |

### US-005: Mode state machine
Planned QA files: `tests/integration/test_us005_modes.py`, `tests/e2e/specs/us005-mode-switch.spec.ts`, `tests/perf/test_mode_latency.py`.
Security controls carried: SEC-02, SEC-07.

| ID | Scenario | Level | Owner | Mode | SEC | Status |
|---|---|---|---|---|---|---|
| T-005-F01 | Valid modes only: exactly 8 accepted; boot starts in photo_frame (sub-part D: night inside the night window, P4) | UNIT + INT-QA | BE, QA | A | | Passing (2026-12-13) |
| T-005-F02 | PUT /mode music returns 200 with ModeState; mode.changed (mode, previous, reason) published within 100 ms; kiosk shows Music within 1 s | INT-QA + PERF + E2E | QA | A | | Passing (2026-12-13) |
| T-005-F03 | Same mode is a no-op: 200, no mode.changed | INT-QA + WS | QA | A | | Passing (2026-12-13) |
| T-005-F04 | Unknown mode (smart_home) gives 422 naming the allowed modes; state unchanged | INT-QA | QA | A | | Passing (2026-12-13) |
| T-005-F05 | reminder_alert via setMode gives 409, state unchanged | INT-QA | QA | A | | Passing (2026-12-13) |
| T-005-F06 | goHome from any non-base mode returns to photo_frame (sub-part D: night window, P4) | INT-QA | QA | A | | Passing (2026-12-13) |
| T-005-F07 | Reminder alert priority: previous mode remembered, restored after resolve or falls to base after inactivity (needs an entry point into reminder_alert, see A-3) | UNIT (ModeManager) | BE | A | | Passing (owner tests re-run by QA 2026-12-13: `backend/tests/unit/test_modes.py::test_alert_preempts_and_returns_to_remembered_mode` (stack remembered, set/cycle/home refused, restored with reason resolved), `::test_alert_resolve_goes_to_base_when_remembered_mode_expired`, `::test_alert_over_admin_ends_admin_session`; `backend/tests/integration/test_modes_dev_api.py::test_cycle_blocked_during_alert`; FE `App.test.tsx` reminder_alert pre-empts every screen and the previous screen returns). AC asserted. E2E from P3. |
| T-005-F08 | Cycle order photo_frame, music, video, ask, photo_frame; admin never in it; absent capabilities skipped; cycleMode while alert shows 409 mode.cycle_blocked (alert sub-part needs A-3) | INT-QA + UNIT | QA, BE | A | | Passing (2026-12-13) |
| T-005-F09 | @offline: every valid mode in turn succeeds | `-m offline` | BE, QA | A | | Passing (2026-12-13) |
| T-005-S01 | Admin mode via mode API is not an admin session: every admin API call still 401 (sub-part D: PIN pad shown, P3; see A-5) | INT-QA + E2E | QA | A | SEC-02 | Passing (2026-12-13) |
| T-005-S02 | Mode API kiosk-only: non-loopback peer gets 401/403 on getMode, setMode, cycleMode, goHome | SEC + INT-QA (forged peer) | BE+QA | A | SEC-02 | Passing (2026-12-13) |
| T-005-S03 | Privilege ceiling: contract and ARCHITECTURE state it (doc check); mode API cannot change any setting (settings snapshot before and after every mode call is equal) | STATIC + INT-QA | QA | A | SEC-07 | Passing (2026-12-13) |

### US-006: Inactivity auto-return to Photo Frame / Night
Planned QA files: `tests/integration/test_us006_inactivity.py`, `tests/perf/test_inactivity_realtime.py`.
Security controls carried: SEC-11 kiosk part (covered by F08/admin variant).

| ID | Scenario | Level | Owner | Mode | SEC | Status |
|---|---|---|---|---|---|---|
| T-006-F01 | Default timeout 30 min in music returns to photo_frame (simClock) | INT-QA + UNIT | QA, BE | A | | Passing (2026-12-13) |
| T-006-F02 | Activity resets timer (2 min timeout; touch at 1:30; still video at 3:00; returns at 3:30 +/- 5 s); activity sources: ui.activity, kiosk REST call, button | INT-QA + WS | QA | A | | Passing (2026-12-13) |
| T-006-F03 | Reminder alert exempt after 5 min (needs an entry point, see A-3) | UNIT | BE | A | | Passing (owner test re-run by QA 2026-12-13: `backend/tests/unit/test_modes.py::test_alert_is_exempt_from_inactivity`, 1-minute timeout, clock advanced 300 s, check_inactivity false and mode stays reminder_alert; `test_alert_preempts_...` asserts inactivity_deadline is None). AC asserted. E2E from P3. |
| T-006-F04 | Night-window target (from P4) | n/a in P1 | QA | D (P4) | | Deferred to P4 |
| T-006-F05 | photo_frame does not "return" to itself: no mode.changed on expiry | INT-QA + WS | QA | A | | Passing (2026-12-13) |
| T-006-F06 | Active media playback counts as activity (simMediaPlaying true; inactivity_deadline null for 10 min) | INT-QA | QA | A | | Passing (2026-12-13) |
| T-006-F07 | Paused or finished media does not count (simMediaPlaying false then expiry returns to photo_frame) | INT-QA | QA | A | | Passing (2026-12-13) |
| T-006-F08 | Admin mode times out to photo_frame (P1 variant; sub-part D: kiosk admin session ended, P3) | INT-QA | QA | A | SEC-11 | Passing (2026-12-13) |

### US-007: systemd units, watchdog and install script
Planned QA files: `tests/integration/test_us007_unitfiles.py` (static), `test_us007_repo_lint.py`, `docs/qa/ONDEVICE-P1.md` (checklist), `tests/perf/device/boot_time.sh`.
Security controls carried: SEC-05, 06, 23, 25, 30, 31, 32, 33 (installer), 35 (unit part).

| ID | Scenario | Level | Owner | Mode | SEC | Status |
|---|---|---|---|---|---|---|
| T-007-F01 | Units exist: backend.service, voice.service, kiosk.service, ollama override | STATIC | QA | A | | Passing (static, run 2026-12-11) |
| T-007-F02 | install.sh on a clean Pi: deps, data dir, migration, services enabled, secret files `/etc/family-companion/backend.env` (root:fc 0640) and `voice.env` (root:fc-voice 0640, only FC_INTERNAL_TOKEN) per ADR-018/SEC-101; re-run exit 0, no duplicates (BACKLOG v0.6) | CI (shellcheck, static) + DEV | DO, QA | H | | On-device: Not run (needs a Pi) |
| T-007-F03 | Crashed backend, voice and kiosk processes restart; health 200 within 15 s | DEV | QA | M | | On-device: Not run (needs a Pi) |
| T-007-F04 | Watchdog restarts a hung backend and journald logs it (automated: Type=notify, WatchdogSec set, backend sends WATCHDOG=1 to a fake NOTIFY_SOCKET and stops when hung) | INT-BE + STATIC + DEV | BE, QA | H | | Passing (static, run 2026-12-11) |
| T-007-F05 | Ollama on 127.0.0.1 only (override file content) and backend runs without Ollama | STATIC + DEV (`ss -tlnp`) | QA | H | | Passing (static, run 2026-12-11) |
| T-007-F06 | Boot to Photo Frame within 60 s (Pi 5) or 90 s (Pi 4), 5 cold boots, maximum reported | DEV (script) | QA | M | | On-device: Not run (needs a Pi) |
| T-007-F07 | voice.service stub: starts, logs "voice pipeline not enabled", healthy without mic (stub run in dev; service on device) | INT-QA + DEV | BE, QA | H | | On-device: Not run (needs a Pi) |
| T-007-F08 | Maintenance boot (BACKLOG v0.6): with `systemd.unit=multi-user.target` the kiosk does not start, backend and voice keep running, tty1 login for the Pi OS first user only, SSH stays masked (RUNBOOK section 7); static part: no unit forces graphical target, SSH masked in install.sh | STATIC + DEV (RUNBOOK section 4 check 25) | DO, QA | H | | Static Passing; on-device Not run |
| T-007-S01 | Host firewall: nftables default-drop inbound except loopback and established; 8000 and 11434 unreachable from another LAN host (ruleset parsed and `nft -c` on CI) | STATIC + CI + DEV | DO, QA | H | SEC-05 | Passing (static, run 2026-12-11) |
| T-007-S02 | Secrets generated at install (>= 256-bit token; voice env file holds only the token, never FC_SECRET_KEY; FC_ENV=prod; both files root-owned 0640, SEC-101; a service user cannot write its env file: check 22) | STATIC (install.sh in a sandbox root) + DEV | DO, QA | H | SEC-06, 23 | Passing (static, run 2026-12-11) |
| T-007-S03 | Four service users, hardening directives on every unit, `systemd-analyze security` <= 4.5 for backend and voice, fc-voice cannot read .env or data dir | STATIC (directive audit) + DEV | DO, QA | H | SEC-25 | Passing (static, run 2026-12-11) |
| T-007-S04 | Kernel egress deny: IPAddressDeny=any plus localhost allow on voice, ollama, backend | STATIC | QA | H | SEC-25 | Passing (static, run 2026-12-11) |
| T-007-S05 | Ollama hardening: OLLAMA_HOST=127.0.0.1:11434, OLLAMA_ORIGINS unset, pinned release with SHA-256, no `curl \| sh` | STATIC + DEV | QA | H | SEC-30 | Passing (static, run 2026-12-11) |
| T-007-S06 | Offline models: HF_HUB_OFFLINE=1, HF_HUB_DISABLE_TELEMETRY=1 in units; models fetched only by install.sh with pinned SHA-256 | STATIC | QA | H | SEC-31 | Passing (static, run 2026-12-11) |
| T-007-S07 | No audio write path: LimitCORE=0 in voice.service; no audio-write calls in backend/services/voice | STATIC (lint test) | QA | A | SEC-35a | Passing (static, run 2026-12-11) |
| T-007-S08 | Frozen installs: install.sh uses `uv sync --frozen` and `npm ci` only | STATIC | QA | A | SEC-32 | Passing (static, run 2026-12-11) |

### US-008: Chromium kiosk launcher (kiosk.sh)
Planned QA files: `tests/integration/test_us008_kiosk_static.py`, `ONDEVICE-P1.md` section 8.
Security controls carried: SEC-26.

| ID | Scenario | Level | Owner | Mode | SEC | Status |
|---|---|---|---|---|---|---|
| T-008-F01 | Launch flags: kiosk mode on frontend URL, `--autoplay-policy=no-user-gesture-required`, no first-run, restore or translate bubbles | STATIC + DEV | QA | H | | Passing (static, run 2026-12-11) |
| T-008-F02 | Waits for backend up to 60 s before opening Chromium (script run with a stubbed curl/chromium on CI), or shows "Starting..." | STATIC + INT-QA (script harness) + DEV | QA | H | | Passing (static, run 2026-12-11) |
| T-008-F03 | Chromium killed: kiosk.service restarts and screen visible within 15 s | DEV | QA | M | | On-device: Not run (needs a Pi) |
| T-008-F04 | No screen blanking after 60 min idle in Photo Frame (DPMS/screensaver) | DEV | QA | M | | On-device: Not run (needs a Pi) |
| T-008-S01 | Chromium runs as fc-kiosk, not in sudo group, not the first user (unit User= asserted; `ps` on device) | STATIC + DEV | QA | H | SEC-26 | Passing (static, run 2026-12-11) |
| T-008-S02 | Managed policy fc.json: URL block-all with allow only http://127.0.0.1:8000/*, devtools, capture, downloads, printing, sign-in, sync, password manager, translate, metrics, extensions off (JSON asserted; `chrome://policy` on device) | STATIC + DEV | QA | H | SEC-26 | Passing (static, run 2026-12-11) |
| T-008-S03 | Required flags present in kiosk.sh; CI grep finds none of the forbidden flags (also in kiosk.service) | STATIC | QA | A | SEC-26 | Passing (static, run 2026-12-11) |
| T-008-S04 | USB keyboard escape attempts (compositor keybinds, Ctrl+Alt+F2..F6, Ctrl+L, Ctrl+T, F12, Alt+F4) and off-allow-list navigation | DEV | QA | M | SEC-26 | On-device: Not run (needs a Pi) |

### US-009: Hardware abstraction with mocks for dev
Planned QA files: `tests/integration/test_us009_hal.py`, `tests/integration/test_us009_dev_gating.py`.
Security controls carried: SEC-21, SEC-39 (HAL part).

| ID | Scenario | Level | Owner | Mode | SEC | Status |
|---|---|---|---|---|---|---|
| T-009-F01 | Profile mock starts on Windows with GPIO/audio/sensor libraries not importable (import blocked in the test); health reports hardware_profile "mock" | INT-QA + INT-BE | QA, BE | A | | Passing (2026-12-13) |
| T-009-F02 | simPressButton `mode` publishes the same button.pressed (button id, press type, timestamp) as the real-GPIO path and is handled identically (a fake GPIO driver feeds the same handler; envelopes compared; see A-7 for what "handled" means in P1) | UNIT + INT-QA | BE, QA | A | | Passing (2026-12-13) |
| T-009-F03 | Sensor simulation (pir_motion, light_lux) is handled exactly like real readings | UNIT + INT-QA | BE, QA | A | | Passing (2026-12-13) |
| T-009-F04 | Devices covered: SNOOZE/DONE, MODE, optional mute, mic, speaker, PIR, ambient light, display power/brightness each have a mock | UNIT (interface inventory) | BE | A | | Owner test (BE/FE in-package or lint); QA has not re-run it |
| T-009-F05 | Optional device absent on pi profile: each missing device logged once at INFO, backend keeps running (fake pi adapters; on-device smoke in checklist) | UNIT + INT-BE | BE | A | | On-device: Not run (needs a Pi) |
| T-009-F06 | GPIO chip cannot be opened on pi profile: backend starts, subsystems.buttons "degraded", overall "degraded", health.changed published, touch UI still works (failure injected) | INT-BE + INT-QA | BE, QA | A | | On-device: Not run (needs a Pi) |
| T-009-S01 | Dev simulator gating: mounted only with FC_ENV=dev AND mock AND loopback bind; needs kiosk header, loopback and application/json even in dev; every x-dev-only op 404 in prod; prod frontend build has no /dev route (`test:dist`) | SEC + INT-QA + CI (`test:dist`) | BE+QA, FE | A | SEC-21 | Passing (2026-12-13) |
| T-009-S02 | Button debounce and rate limit: 6 events in 1 s accepts at most 5; no button combination grants admin or changes a security setting | UNIT + INT-QA | BE, QA | A | SEC-39 | Passing (2026-12-13) |

### US-010: Cloud-integration guardrail
Planned QA files: `tests/integration/test_us010_integrations.py`, `tests/e2e/specs/us010-no-integration-ui.spec.ts`, `ONDEVICE-P1.md` section 10.
Security controls carried: SEC-25, SEC-31, SEC-38 (registry part).

| ID | Scenario | Level | Owner | Mode | SEC | Status |
|---|---|---|---|---|---|---|
| T-010-F01 | listIntegrations returns the 8 entries (google_photos, google_drive, youtube, spotify, youtube_music, weather, cloud_tts, claude) with approval_id C1 to C8, status disabled, available false, reason not_approved; loopback Health shows the same 8 | INT-QA + INT-BE | QA, BE | A | | Passing (2026-12-13) |
| T-010-F02 | No outbound traffic by default: zero non-local connections across the whole automated suite (session-wide socket guard proven effective by a negative test that tries a connect and expects the guard to raise) | INT-BE + INT-QA (conftest guard + self-test) | BE, QA | A | SEC-25 | Passing (2026-12-13) |
| T-010-F03 | Enable flag for an unavailable integration: log "integration <name> not available", stays disabled, backend keeps running (key name needed, see A-8) | INT-BE | BE | A | | Passing (2026-12-13) |
| T-010-F04 | Disabled integrations invisible: no error, spinner or empty card on any kiosk screen | E2E + UNIT | QA, FE | A | | Passing (2026-12-13) |
| T-010-S01 | Zero application connections on the Pi during boot and 10 min idle (tcpdump) plus kernel IPAddressDeny | DEV | QA | M | SEC-25 | On-device: Not run (needs a Pi) |
| T-010-S02 | Model libraries cannot fetch: HF_HUB_OFFLINE=1, missing model path gives a clear local error and no download attempt | UNIT | BE | A | SEC-31 | Passing (2026-12-13) |
| T-010-S03 | Registry carries egress_hosts, empty while disabled | INT-QA | QA | A | SEC-38 | Passing (2026-12-13) |

### US-011: Secrets and network-exposure baseline
Planned QA files: `tests/integration/test_us011_baseline.py`, `test_us011_bind.py`.
Security controls carried: SEC-03, 04, 05, 06, 22, 23.

| ID | Scenario | Level | Owner | Mode | SEC | Status |
|---|---|---|---|---|---|---|
| T-011-F01 | .env.example documents every variable the backend reads (static scan of `FC_*` reads vs the file; comments present; no real values); .env in .gitignore | STATIC | QA, BE | A | SEC-23 | Passing (2026-12-13) |
| T-011-F02 | install.sh creates or finds backend.env (root:fc 0640) and voice.env (root:fc-voice 0640): root owns, the service user reads and cannot write (BACKLOG v0.6, SEC-101; was: .env 600 owned by the service user) | STATIC (install.sh sandbox) + DEV | DO, QA | H | SEC-23 | On-device: Not run (needs a Pi) |
| T-011-F03 | Default config: HTTP and WS listen on 127.0.0.1 only (psutil listening sockets of the subprocess in dev; `ss -tlnp` on the Pi) | INT-QA + DEV | QA | H | SEC-04 | Passing (2026-12-13) |
| T-011-F04 | No UPnP or NAT-PMP: no miniupnpc/natpmp dependency or call in lockfiles and source | STATIC | QA | A | | Passing (2026-12-13) |
| T-011-F05 | Canary secret TEST_SECRET_123 in .env never appears in logs through startup and requests | INT-QA | QA | A | SEC-22 | Passing (2026-12-13) |
| T-011-S01 | Weak or placeholder FC_SECRET_KEY / FC_INTERNAL_TOKEN (empty, short, equal to .env.example placeholder): exit non-zero, names variable not value | SEC + INT-QA (subprocess) | BE+QA | A | SEC-23 | Passing (2026-12-13) |
| T-011-S02 | FC_BIND_HOST 0.0.0.0, ::, or non-private address refused; default is literal 127.0.0.1 (private-address behaviour is ambiguous, see A-9) | SEC + INT-QA | BE+QA | A | SEC-04 | Passing (2026-12-13) |
| T-011-S03 | uvicorn runs with proxy headers disabled; Vite dev server binds to localhost only | STATIC + INT-QA | QA | A | SEC-03 | Passing (2026-12-13) |
| T-011-S04 | /internal/voice: token only in Authorization Bearer, constant-time compare (code review item, not black-box testable; QA verifies use of `hmac.compare_digest`), loopback only, any Origin rejected, a second valid connection replaces the first with a WARNING | SEC + WS | BE+QA | A | SEC-06 | Passing (2026-12-13) |

## 3. On-device checklist index (Hybrid and Manual rows; to be expanded into `docs/qa/ONDEVICE-P1.md`)
Environment: Raspberry Pi 5 (Pi 4 for the 90 s boot), image per Q25, `scripts/install.sh` run as documented, a second LAN host for reachability tests, a USB keyboard.

| Check | Story ids | Evidence |
|---|---|---|
| install.sh clean run, re-run idempotent, file modes (backend.env root:fc 0640, voice.env root:fc-voice 0640, data dir 0700, DB/WAL/SHM 0600) | T-007-F02, T-011-F02, T-002-S03 | command transcripts |
| Crash recovery of backend, voice, kiosk (kill -9) within 15 s; watchdog hang test (SIGSTOP backend) | T-007-F03, F04 | journald excerpts |
| `ss -tlnp` (8000 and 11434 on 127.0.0.1 only); port scan from LAN host finds nothing | T-007-F05, S01, T-011-F03 | ss and nmap output |
| nftables ruleset active; ping/curl from LAN fails | T-007-S01 | ruleset dump |
| Service users, groups, hardening, `systemd-analyze security` <= 4.5, fc-voice denied on .env and data dir | T-007-S02, S03, T-008-S01 | analyze output |
| Boot to Photo Frame: 5 cold boots (Pi 5 <= 60 s; Pi 4 <= 90 s), maximum reported | T-007-F06 | timing log |
| Kiosk: flags, `chrome://policy` (allow-list only 127.0.0.1:8000), no blanking for 60 min, Chromium kill recovery, USB keyboard escape matrix | T-008-F01, F03, F04, S02, S04 | photos, notes |
| tcpdump during boot plus 10 min idle: zero non-local packets from the product | T-010-S01 | pcap summary |
| Optional-device-absent and GPIO-chip-failure smoke on real hardware | T-009-F05, F06 | log lines |

## 4. Ambiguities: resolutions (v0.2, 2026-12-10)
All 16 ambiguities raised in v0.1 are resolved. Where the product-owner (PO) and the architect (ADR-028) overlap, the ADR governs technical behaviour. Tests encode exactly the answer in the last column.

| # | Story / scenario | Resolution (source) | What the QA test asserts |
|---|---|---|---|
| A-1 | US-004 F01 | PO (BACKLOG US-004): 100 events, publish call to client receipt, **p95 <= 200 ms and no single event > 1 s** | `tests/perf/test_ws_latency.py` (p95 and max); also asserted at the WS level in `test_us004_ws.py` with 20 events |
| A-2 | US-004 F06/F07 | ADR-028 D4: first `ui.activity` accepted, then max 1 per 10 s per client; extras dropped silently, no timer reset, **not** counted toward the 20-invalid-frames rule | frames at t0, t0+~1 s (dropped: deadline unchanged), 50 extra frames (socket still open, no 1008). t0+11 s case needs simClock (offset) and is asserted via the dev clock hook |
| A-3 | US-005 F07/F08, US-006 F03, US-003 F03 | ADR-028 D5 + PO: **no dev hook**. reminder_alert covered by backend in-process tests (ModeManager, `enter_alert()` via `app.state`) and frontend Vitest. **E2E from P3** | QA black-box tests cover only the 7 reachable modes and `setMode(reminder_alert)` = 409. Rows marked "Automated in-process P1, E2E P3" |
| A-4 | US-006 F08, US-005 S01 | Unchanged: P1 variant only (admin times out to photo_frame; admin API 401); PIN pad is P3 | as v0.1 |
| A-5 | US-003 F03 vs US-005 S01 | PO (BACKLOG US-003): P1 Admin placeholder is a **locked screen**: title "Admin", time, the text "Locked", no data, no input field of any kind, no call to `/api/v1/admin/*` | E2E `us003-shell.spec.ts` asserts text "Locked", zero `input/textarea/select/button` elements inside the admin screen and zero requests to `/api/v1/admin/` |
| A-6 | US-002 F04 | ADR-028 D6: revision 0001 inserts the default night_settings row; `backend.db.seed` also ensures it (only if the table is empty). **photo_brightness is a REAL fraction 0.0..1.0**, default 0.20; AC range is `0.10 <= x <= 0.25`; DB CHECK 0..1 | default row values; `upgrade head` twice + seed twice leaves exactly 1 row; the CHECK rejects 1.5 and -0.1 |
| A-7 | US-009 F02 | PO (BACKLOG US-009): both paths (simPressButton and fake GPIO driver) produce identical `button.pressed` (button, press); both reset the inactivity timer; both debounced and capped at 5/s; **neither changes the mode** in P1 (MODE button does not call cycleMode until US-029) | WS + REST: press `mode` in music with a deadline set: `button.pressed` frame received, `inactivity_deadline` moved forward, mode still `music`; 6 presses in 1 s give at most 5 frames. The fake-GPIO half is BE's in-package test (QA audits) |
| A-8 | US-010 F03 | ADR-028 D7: key `integrations.<name>.enabled`; env `FC_INTEGRATIONS__GOOGLE_PHOTOS__ENABLED=true`; WARNING `integration <name> not available`; stays `disabled`, reason `not_approved`; startup continues | subprocess with the env var: health 200, integration `disabled`, log line present |
| A-9 | US-011 S02 | PO (PRD A-16 v0.6): in P1..P10 **any** FC_BIND_HOST other than `127.0.0.1` is refused, including private LAN addresses | parametrised: `0.0.0.0`, `::`, `192.168.1.20`, `10.0.0.5`, `8.8.8.8`, `localhost`? (only the literal `127.0.0.1` is asserted accepted; `localhost` is not asserted either way) |
| A-10 | US-001 S03/S06 vs S04 | ADR-028 D1: **Host 400 > Origin 403 > route 404/405 > auth 401/403 > 415 > 413 > 422**; public operations pass step 5 trivially | `test_us001_check_order.py` pairs of faults (bad Host + bad Origin, unauthenticated + text/plain, unauthenticated + oversized, 415 + 413 + 422) |
| A-11 | US-001 F01 | ADR-028 D8 + PO table: (mock, no Ollama) gives `status: "degraded"`, `subsystems.ollama: "absent"`, db "ok", HTTP 200. Other absent optional subsystems never degrade | asserted literally; the (mock, Ollama running) row needs a fake Ollama on 127.0.0.1:11434 and is marked skip-if-port-busy (the suite requires 11434 free, TEST-PLAN 3.2) |
| A-12 | US-001 S12 / US-003 S02 | ADR-028 D2: canonical CSP (11 directives, no `unsafe-inline`), exactly one CSP header | directive-by-directive, order-insensitive, on `/`, `/api/v1/health`, a 404 and a 422 response |
| A-13 | US-007 S03 | ADR-028 D9: target <= 4.5 for backend and voice on the device systemd (Bookworm = systemd 252); record `systemctl --version` with each score; CI score advisory only | on-device list (ONDEVICE) |
| A-14 | US-008 F02 | PO: **waiting is the behaviour** (health 200 first; black screen; one WARNING per 60 s, keeps waiting, never opens Chromium on an unreachable URL; Chromium within 5 s of health 200). "Starting..." covers later outages (kiosk page) | `test_us008_kiosk_static.py` greps the loop; the 5 s part is on-device |
| A-15 | US-004 S04 | ADR-028 D3: 9th `/ws` handshake refused with HTTP **403 and `application/problem+json` body, code `ws.too_many_clients`**, no close frame; same denial mechanism for 400 bad_host, 403 bad_origin, 403 auth.forbidden | status 403 asserted via the `websockets` InvalidStatus response, body code asserted when readable |
| A-16 | US-006 F02 | PO: simClock tests plus **one real-time smoke at a 1-minute timeout** are enough for the +/- 5 s tolerance | `tests/perf/test_inactivity_realtime.py` (marked slow; 60 s + margin) |

Other decisions folded in (docs/approvals.md and ADR-027): Q4 approved X3, X5, X6, X8, X9 and declined X1, X2, X4, X7, X10, X11, X12, so the schema test (T-002-F01) expects REQ section 6 plus exactly these additions (`family_members.aliases`, `reminders.pre_alert_minutes/max_repeats/repeat_interval_minutes`, table `photo_folders`, `photos.imported_at`, `quiz_questions.source/reviewed`) and **fails if any declined item exists** (no `difficulty`, `anniversary`, `music_prefs`, `festival`, reminder-history, audit timestamp columns). X5/X9 column types and defaults per ADR-027 (reviewed default 0, source CHECK bank/manual/llm, max_repeats 3, repeat_interval_minutes 2, pre_alert_minutes NULL). Q25 Bookworm: boot-time and systemd-analyze evidence is on Bookworm (systemd 252). Q29: five service users `fc, fc-voice, fc-kiosk, fc-decode, ollama` (T-007-S03 asserts five, not four). Q24: SSH disabled (on-device check 9). Scenarios on the device (US-007, US-008) are **manual/deferred**, tracked in `docs/release/RUNBOOK.md` section 4.

## 5. Gaps check (no AC uncovered)
All 120 Gherkin scenarios of US-001..US-011 have an ID and a planned test. Scenarios with a deferred sub-part (T-005-F01, F06, S01; T-006-F08) have P1-executable parts covered and the rest tracked to P3/P4. T-006-F04 is wholly deferred (P4). No scenario is currently without a planned automated or on-device test.

## 6. Run log (2026-12-13)
| Suite | Result |
|---|---|
| `tests/integration` + `tests/perf` (run 4, FC_QA_TIME_FACTOR=4) | 326 passed, 2 skipped, 3 failed; the 3 failures were BUG-003 and BUG-004 and are re-verified passing |
| `-m offline backend/tests tests/integration` | 244 passed, 2 skipped |
| `tests/perf` alone | 3 passed (WS p95 1.3 ms; mode latency; 1-minute real-time inactivity smoke) |
| `tests/e2e` (Chromium, landscape + portrait, axe included) | 54 passed |
| Skips | POSIX file modes (T-002-S03, Pi); createAdminSession media-type check (P3, US-094) |
Bugs BUG-001..004 are Verified. Not covered in P1: on-device rows (docs/qa/ONDEVICE-P1.md), reminder_alert black-box (P3), Night-window targets (P4).

### Final regression (2026-12-13)
Integration + perf 328 passed, 1 failed (test defect, corrected), 2 skipped; `-m offline` 257 passed, 2 skipped; E2E 54 passed. Rows moved to "Owner test", "On-device: Not run" or "Deferred" are listed in `docs/qa/QA-REPORT.md` section 2. US-007/US-011 wording updated for BACKLOG v0.6 (root:fc 0640 / root:fc-voice 0640 secret files; maintenance boot T-007-F08).

### Backlog v0.7 (2026-12-13)
US-095 (added to P3) and the notes on US-035, US-091 and US-094 are P3 scope: no P1 row changes. They will need new rows when P3 starts (US-094 admin session activates the deferred sub-parts of T-005-S01, T-006-F08 and the createAdminSession 415 check). BUG-005 (cursor over buttons, found in UAT U-4) added and Verified; E2E suite is now 68 tests.
