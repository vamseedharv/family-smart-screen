# Test Plan: Family Companion, Phase 1 (E-01 Scaffold, US-001 to US-011)
Owner: qa-engineer · Status: Draft v0.1 (2026-12-10, written ahead of the scaffold) · Sources: PRD v0.5, BACKLOG (P1), ARCHITECTURE §9, ADR-015, THREAT-MODEL §8.1, openapi.yaml 0.2.0, websocket-events.md v0.2 · Companion: `docs/qa/TRACEABILITY.md`

## 1. Scope
**In scope (Phase 1)**
- US-001 to US-011: backend skeleton, SQLite schema, kiosk shell (8 placeholder modes), WebSocket bus, mode state machine, inactivity return, systemd units and install script, Chromium kiosk launcher, hardware mocks, integration guardrail, secrets and network baseline.
- All P1-Blocking security acceptance criteria carried by those stories (SEC-01 to SEC-06, SEC-07, SEC-09 reservation, SEC-12, SEC-16 contract rule, SEC-18 to SEC-23, SEC-25, SEC-26, SEC-30 to SEC-33, SEC-35, SEC-37 to SEC-40).
- Offline / no-LLM behaviour (NFR-08) for every `@offline` scenario.
- Non-functional smoke checks that P1 owns: WS delivery latency, reconnect, startup and fail-fast timings, boot-to-Photo-Frame (on device), axe scan of the placeholder screens.

**Out of scope (Phase 1)**
- Anything in US-012 onward (photos, reminders, night window, voice, LLM, quiz, media, Google Photos, admin PIN and sessions). Scenarios that name a later phase are marked **Deferred** in the traceability matrix with the phase that activates them (night window target, PIN pad, admin session timeout, `ui.media`).
- Security review itself (security-reviewer owns it). QA verifies the *observable* AC and the `-m security` suite by name; it does not replace the security review.
- Real-model accuracy, Tamil/Telugu STT, real GPIO electrical behaviour beyond the on-device checklist.
- Product code changes. QA files bugs (`docs/qa/bugs/BUG-###.md`); it never edits product code.

## 2. Test levels and tools
Ownership follows OWNERSHIP.md rule 3: tests follow their code. QA writes only under `tests/` and `docs/qa/`; backend and frontend engineers own their own unit and in-package integration tests. QA maps and independently audits those tests in TRACEABILITY.md.

| Level | What | Tool | Owner / location | Runs where |
|---|---|---|---|---|
| Unit (backend) | Settings, ModeManager, inactivity timer, HAL mocks, debounce, registry, redaction | pytest, pytest-asyncio, time-machine, pytest-socket | backend-engineer, `backend/tests/unit/` | quality gate |
| Integration (backend, in-package) | App factory, REST + WS via httpx/TestClient, schema, migrations, drift, REQ §6 schema test, SIGKILL durability, `-m offline`, `-m security` | pytest, httpx AsyncClient, real SQLite in tmp dir | backend-engineer, `backend/tests/integration/` | quality gate |
| Unit (frontend) | Shell, mode screens, `useWebSocket` (mock WS server), no-raw-HTML, gesture lockdown, axe on key screens | Vitest, React Testing Library, jsdom, jest-axe | frontend-engineer, `frontend/src/**/*.test.ts(x)` | quality gate |
| Cross-process integration | Real `uvicorn` subprocess: start/health timing, fail-fast exit codes, bind sockets, logs, SIGKILL restart, secret/bind refusal at process level, repo/static assertions (layout, unit files, kiosk flags, Chromium policy, `.env.example` coverage) | pytest + httpx + websockets + psutil | **qa-engineer**, `tests/integration/` | quality gate (the gates run `tests/integration`) |
| Contract / API black box | Every operation in `openapi.yaml` (status, schema, error envelope RFC 9457, 401/403, 415, 413, 422), generated from the spec; WS envelope shape | pytest generated from spec, jsonschema, optional Schemathesis (CI) | qa-engineer `tests/integration/contract/`; Schemathesis run by devops in CI | gate + CI |
| WebSocket | Snapshot-first, envelope fields, seq/boot_id, multi-client, malformed frames, 1008/1009 closes, 8-client cap, CSWSH | pytest + `websockets` | qa-engineer `tests/integration/ws/` (+ backend in-package WS tests) | gate |
| E2E | Kiosk journeys against **built SPA served by the backend in mock mode** (not Vite dev, so CSP and prod routes are real) | Playwright (Chromium), own `package.json` | qa-engineer `tests/e2e/` | CI + pre-Gate 2 (not in per-task gates) |
| Accessibility | WCAG 2.2 AA on the 8 placeholder screens, portrait and landscape; large-text legibility | `@axe-core/playwright`, jest-axe | qa-engineer (E2E), frontend-engineer (unit) | pre-Gate 2 |
| Performance smoke | WS delivery, mode.changed, reconnect, health-ready, fail-fast timings | pytest timing harness (`tests/perf/`), Playwright timing | qa-engineer `tests/perf/` | dev machine + CI (soft), Pi (authoritative) |
| On-device (manual or scripted) | systemd, install.sh, kiosk, GPIO, boot time, firewall, user/permission model, `ss`, `systemd-analyze security`, tcpdump | Checklist `docs/qa/ONDEVICE-P1.md` (to be written once install.sh exists), shell scripts under `tests/perf/` | qa-engineer executes; devops-engineer supports | Raspberry Pi 5 (and Pi 4 for the 90 s boot) |
| Static / CI scans | ruff incl. `S` rules, mypy strict, ESLint `react/no-danger`, gitleaks, semgrep, pip-audit, npm audit, `systemd-analyze verify` | per ARCHITECTURE §9.4 | architect (gates), devops (`.github/`) | gate / CI |
| Security | Delegated review: security-reviewer. QA verifies the `-m security` suite by name, content and runtime (<30 s) | pytest `-m security` | backend-engineer writes; qa-engineer audits and adds black-box tests | gate |

### 2.1 Independence rules for QA tests
- Tests are written from the Gherkin and the contract, **not** from the implementation. Expected values (REQ §6 column list, allowed modes, cycle order, header values, status codes) are transcribed independently from REQ, openapi.yaml and the AC, never imported from product code.
- Route and operation lists come from parsing `openapi.yaml` at test time, so a new operation is covered automatically.
- A test that cannot fail is not accepted: for each security test QA also runs a "mutation check" once (temporarily weaken the control in a scratch copy, confirm the test fails). Results noted in the QA report.

## 3. Test data and environments

### 3.1 Environments
| Env | Description | Used for |
|---|---|---|
| **E-DEV** | Windows 11, Git Bash, uv, Node 24 LTS, `FC_ENV=dev`, `hardware.profile=mock`, data dir `./data` (tests use per-test tmp dirs), bind 127.0.0.1. Ollama for Windows **stopped** (suite asserts nothing listens on 11434). | All automated levels |
| **E-CI** | Linux (ubuntu) runner, same commands, plus `systemd-analyze verify`, shellcheck and an aarch64 job (devops). Network namespace with loopback only is available (`unshare -n`) for subprocess egress checks. | Gates, E2E, security scans |
| **E-PI5** | Raspberry Pi 5 8 GB, Bookworm 64-bit (Q25 may change the release), real display, GPIO buttons, installed with `scripts/install.sh`, `FC_ENV=prod`, `hardware.profile=pi` | On-device checks, boot time (60 s limit) |
| **E-PI4** | Pi 4, same image | Boot time (90 s limit, A-13), optional |
| **Prod-like local** | `FC_ENV=prod`, mock profile, built SPA served by backend on 127.0.0.1:8000, test secrets from a generated `.env` in a tmp dir | Prod-surface, CSP, headers, E2E |

**On-device items are manual or deferred.** No Pi is assumed available while the scaffold is built. Every on-device case is listed in TRACEABILITY.md with status "Not run (needs Pi)". Before Gate 2 the human either provides a Pi (cases executed, evidence in `docs/qa/evidence/`) or explicitly accepts those cases as deferred to the install-time checklist. The QA report will state which, and a GO is **conditional** while any P1-Blocking on-device security case is unexecuted (see §6).

### 3.2 Offline / no-LLM approach (NFR-08, all `@offline` scenarios)
Layered, because a single mechanism cannot cover every process boundary on Windows:
1. **In-process (all backend suites).** `pytest-socket` with `--disable-socket --allow-unix-socket` plus an allow-list for loopback (127.0.0.1, ::1) is enabled **session-wide in `conftest.py`** (backend-engineer owns it in `backend/tests/`; QA mirrors it in `tests/integration/conftest.py`). Any non-loopback connect raises and fails the test (US-010 outbound spy).
2. **Startup with all integrations disabled** makes zero connection attempts: patch `socket.socket.connect`/`getaddrinfo` spy during app start and assert the recorded non-loopback attempt list is empty.
3. **Subprocess (real uvicorn).** On CI Linux, run the backend under `unshare -n` (loopback up, nothing else). On Windows dev, poll `psutil.Process(pid).net_connections()` during startup plus 10 s idle and assert every remote address is loopback. Residual risk: DNS lookups and very short connections can be missed; authoritative proof is the on-device tcpdump (T-010-05).
4. **Browser.** Playwright listens to every request/websocket; any origin other than the app origin (127.0.0.1:8000 or the test port) fails the test. Fonts, including Tamil and Telugu, must come from that origin.
5. **Ollama stopped.** A session fixture checks that TCP 11434 is closed and **fails loudly** if it is open (so an offline pass cannot be a false pass on a machine that runs Ollama). Env `OLLAMA_HOST` is pointed at an unused loopback port for the suite.
6. **Model libraries.** `HF_HUB_OFFLINE=1` and `HF_HUB_DISABLE_TELEMETRY=1` asserted in the process env and in the unit files.
Marker: `@pytest.mark.offline`. Command: `uv run --frozen pytest -q -m offline backend/tests tests/integration` (must pass 100 %).

### 3.3 `pytest -m security` suite (US-001, SEC-40)
- Command (exactly as in US-001): `uv run --frozen pytest -q -m security backend/tests`.
- QA verifies by name that all **nine** rows of the US-001 table exist, pass, and complete in **< 30 s** (wall time recorded in each QA run). The suite must also run inside the main suite.
- QA keeps a "required security tests" manifest (`tests/integration/security_manifest.yaml`) listing the nine rows and the test ids expected; a QA test fails if a row has no matching collected test (guards against silent deletion). The "65 KB" body test must use at least 66,560 bytes (65 x 1024), because 64 KB = 65,536.
- From P2, P3, P5 the suite grows (path traversal, PIN policy, intent ceiling); not in P1 scope.

### 3.4 Test data
| Data | Source | Notes |
|---|---|---|
| Config | Generated `settings.yaml` and `.env` in a per-test tmp dir; real random test secrets created at runtime (never stored, never printed) and a placeholder value copied from `.env.example` for the refusal tests | No real secrets anywhere (CLAUDE.md rule 6) |
| Canary values | Fixed strings: `TEST_SECRET_123` (US-011), a canary PIN, a canary token, a canary transcript, a canary reminder title | Scanned in captured stdout/stderr and every error body |
| REQ §6 column list | Transcribed independently from `family_companion_requirements.md` §6 into `tests/integration/fixtures/req6_schema.yaml` | Cross-check of the backend-engineer's own schema test |
| Hostile headers | Fixed matrix: Host (`evil.test`, `evil.test:8000`, `127.0.0.1.evil.test`, empty, duplicate), Origin (`http://evil.test`, `null`, missing), `X-Forwarded-For: 127.0.0.1`, `Forwarded`, `X-FC-Client: kiosk` | Used by REST and WS tests |
| Contract | `docs/architecture/api/openapi.yaml` parsed at runtime | No hand-copied route list |
| Viewports | 1920x1080, 1080x1920 (US-003); 1200x1200 optional extra | |
| Time | `simClock` dev hook + `time-machine`; inactivity timeout shortened to 1 to 2 min by config for tests | Timing asserts are against the fake clock; the real-time smoke is a separate test |

### 3.5 Bounded-load and concurrency cases (explicit, as required)
Empty/zero inputs, boundary sizes (exactly 64 KB, 64 KB + 1, 66,560 bytes), unicode and RTL member names (including Tamil, Telugu, `<b>Amma</b>`), 8 concurrent WS clients plus a 9th, 21 invalid frames in a minute, 6 and 5 buttons in one second, double-submit of `setMode`, concurrent `setMode` and `cycleMode` (final state consistent and every change published once, in order), double start of the same unit port.

## 4. Risk-based priorities
| # | Area | Risk | Test depth |
|---|---|---|---|
| 1 | Request trust boundary (Host, Origin, CSWSH, loopback identity, proxy headers) | High / Critical: a bypass lets any web page or LAN host drive the device (DNS rebinding) | Deepest: matrix of hostile headers on REST and WS, black box plus the named `-m security` suite, mutation check |
| 2 | Default-deny route inventory and contract conformance | High: a forgotten route is unauthenticated | Generated from openapi.yaml, every operation, 401/403 without creds, startup refusal test |
| 3 | No outbound traffic / offline | High (privacy promise, NFR-08, NFR-09) | Layered (§3.2) plus on-device tcpdump |
| 4 | Secrets and bind refusal, log hygiene | High | Process-level tests, canary scan across all levels |
| 5 | Prod vs dev surfaces (`/dev/sim`, `/docs`) | High: dev hooks reachable in prod | Contract-driven 404 test under prod profile, dist bundle test, dev-mode refusal cases |
| 6 | Mode state machine and WS bus (core runtime contract) | Medium-High: everything later depends on it | Full scenario coverage, concurrency, ordering, reconnect, perf |
| 7 | systemd hardening, firewall, service users, kiosk lockdown | High but only verifiable on device | Static unit-file assertions in the gate plus a manual Pi checklist (escape attempts with USB keyboard, ss, nftables, `systemd-analyze security`) |
| 8 | SQLite schema fidelity and durability | Medium: schema drift breaks later phases | Independent REQ §6 comparison, idempotent migration, constraints, SIGKILL |
| 9 | Kiosk shell rendering, CSP, gestures, a11y | Medium | E2E + axe on 8 screens x 2 orientations |
| 10 | Hardware mocks and debounce | Medium | Unit + black-box through the sim API |
| 11 | Inactivity timer | Medium | Fake-clock tests, boundary at the timeout, media-playing exemption |

## 5. Entry criteria
**To start writing tests (foundation):** this plan and the traceability matrix reviewed by product-owner and solution-architect.
**To start executing a story's automated tests:**
- The scaffold task is merged to the working branch: `pyproject.toml`, `uv.lock`, `frontend/` with Vitest, `tests/e2e/` and `tests/integration/` runners installable with the commands in ARCHITECTURE §9.3.
- The story's code compiles and its own unit tests are green in the quality gates.
- `openapi.yaml` and `websocket-events.md` unchanged or the change announced (CLAUDE.md rule 3).
- For E2E: built SPA served by the backend and the `/dev/sim` hooks mounted in dev/mock.
**To start on-device testing:** `scripts/install.sh`, `systemd/*`, `scripts/kiosk.sh` and `fc.json` exist and a Pi is available.

## 6. Exit criteria (Phase 1 GO, input to Gate 2)
- 100 % of P1 acceptance criteria that are testable in the dev/CI environment have a passing automated test (current target: 120 scenarios in the matrix; the count of automated vs on-device cases is in TRACEABILITY.md).
- Zero open **Critical** or **High** bugs.
- Quality gates green (ARCHITECTURE §9.4), including `-m security` < 30 s and `-m offline` 100 %.
- No serious or critical axe violations on the 8 placeholder screens in both orientations.
- Performance smoke within target: WS delivery <= 200 ms (p95 and max of 100 events on loopback), `mode.changed` published <= 100 ms after setMode, kiosk renders the new mode <= 1 s, reconnect <= 5 s after healthy, `GET /health` 200 <= 10 s after start, invalid config exits non-zero <= 5 s.
- On-device cases: either executed on a Pi with evidence and passing (boot <= 60 s, restart <= 15 s, firewall, hardening exposure <= 4.5, escape attempts, tcpdump zero non-local), or listed as **deferred with the human's explicit acceptance**. The recommendation is **GO** only with all P1-Blocking on-device security cases executed; otherwise **CONDITIONAL GO** with the unexecuted list stated plainly.
- Traceability: no AC left uncovered; every "Deferred" has a named later phase.

## 7. Defect management
- One file per bug: `docs/qa/bugs/BUG-###.md` from `BUG-TEMPLATE.md`, with linked story and SEC id, exact steps, expected vs actual, evidence. The owning engineer is messaged by name (backend-engineer, frontend-engineer, devops-engineer, solution-architect for contract defects).
- Fix is re-tested by QA; QA closes or re-opens. A fix without a regression test in the owner's or QA's suite is not closed.
- **Severity scale**
  | Severity | Definition (Phase 1 examples) | Gate effect |
  |---|---|---|
  | **Critical** | Security control from the P1-Blocking list bypassed or absent (e.g. forged Host accepted, `/dev/sim` reachable in prod, LAN bind accepted, secret in logs, outbound connection made); data loss or corruption; backend or kiosk cannot start; service cannot recover from a crash | Blocks Gate 2, fix immediately |
  | **High** | An acceptance criterion fails with no workaround; wrong status code or envelope on a core endpoint; WS bus loses or misorders events; mode machine reaches an invalid state; timing target missed by more than 2x; serious a11y violation | Blocks Gate 2 |
  | **Medium** | AC met in the main path but fails an edge or boundary case; timing target missed by less than 2x; unclear error text; flaky behaviour with a workaround | Fix before UAT if cheap, else tracked with owner approval |
  | **Low** | Cosmetic, logging wording, docs mismatch with no behavioural impact | Tracked |
- **Flaky tests** are bugs: a test that fails once in 20 runs is quarantined only with a linked bug and owner, never silently retried.
- Ambiguous or untestable AC are raised to product-owner (behaviour) or solution-architect (contract) in the QA report and logged in TRACEABILITY.md notes; QA does not choose an interpretation silently.

## 8. Reporting
Per run: pass/fail counts per level, coverage of AC (matrix), open bugs by severity, security suite wall time, offline suite result, perf numbers, a11y result. Final `docs/qa/QA-REPORT.md` with GO / NO-GO before Gate 2.

## 9. Risks to the test effort
| ID | Risk | Mitigation |
|---|---|---|
| QR-1 | No Pi available: 23 of 120 P1 cases (19 %: 17 hybrid, 6 manual) (systemd, firewall, kiosk escape, boot time, tcpdump) cannot be proven in dev | Static unit-file/ruleset assertions in the gate as a partial proxy; written on-device checklist; human decides at Gate 2 to supply a Pi or accept deferral. Reported openly, never counted as passed. |
| QR-2 | Subprocess/E2E tests cannot use `pytest-socket` and Windows has no netns, so egress proof is weaker on dev | CI Linux `unshare -n` job; psutil polling; browser request guard; authoritative tcpdump on device |
| QR-3 | WS latency (200 ms) and timer tolerances (+/- 5 s) are flaky on loaded CI machines | Measure p95/max over 100 samples, warm-up discarded; Pi measurement is authoritative; thresholds not widened without a bug or ADR |
| QR-4 | Timers use a fake clock (`simClock`); real asyncio timers could still drift | One real-time smoke (timeout 1 min) alongside the fake-clock tests |
| QR-5 | Tests sharing a SQLite file or fixed port 8000 collide | Every subprocess test gets a free port and a tmp data dir (`FC_*` overrides); no shared state |
| QR-6 | Reminder-alert and admin-session states cannot be reached in P1 through any contract operation (see TRACEABILITY ambiguity list A-3, A-4) | Request a unit-level ModeManager test from backend-engineer or a dev hook from the architect; until then those scenarios are covered only in-process |
| QR-7 | The Playwright MCP server failed to connect in this session; interactive exploratory testing in a browser is blocked until it is fixed. Scripted Playwright (npm) is independent of it and unaffected | Lead/human to fix the MCP config; exploratory sessions scheduled after scaffold |
| QR-8 | Several AC contain ambiguities (list in TRACEABILITY.md §4); tests encode a guess otherwise | Questions raised before test code is written; tests only written against confirmed behaviour |
| QR-9 | Contract or AC drift (openapi 0.2.0 vs implementation) | Contract test generated from the spec on every run; any contract change needs ADR plus notice (CLAUDE.md rule 3) |

## 10. Commands (to be confirmed against CLAUDE.md "Tech stack & commands" once the scaffold lands)
| Purpose | Command |
|---|---|
| Quality gates | per `.claude/quality-gates.txt` (ARCHITECTURE §9.4) |
| Security suite | `uv run --frozen pytest -q -m security backend/tests` |
| Offline suite | `uv run --frozen pytest -q -m offline backend/tests tests/integration` |
| QA integration | `uv run --frozen pytest -q tests/integration` |
| E2E | `npm --prefix tests/e2e ci` then `npm --prefix tests/e2e test` |
| Perf smoke | `uv run --frozen pytest -q -m perf tests/perf` (device scripts in `tests/perf/device/`) |
