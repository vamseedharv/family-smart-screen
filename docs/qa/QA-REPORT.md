# QA Report: Phase 1 (US-001 to US-011)
Owner: qa-engineer · Date: 2026-12-13 · Branch: feat/phase-1-scaffold (uncommitted working tree) · Plan: `docs/qa/TEST-PLAN.md` · Matrix: `docs/qa/TRACEABILITY.md`

## Recommendation: GO for Gate 2 (UAT on the PC), with the on-device rows explicitly carried
Exit criteria: all P1 acceptance criteria that can be exercised off-device have passing automated tests; zero open Critical or High bugs; quality gates green for the QA files (`ruff check .`, `ruff format --check .` clean); axe scan has no serious or critical violations.
Caveat for the human: 11 scenarios plus RUNBOOK checks 1 to 25 can only be proven on a Raspberry Pi and have **not been run** (no device available). Accepting GO means accepting that risk until a Pi run (`docs/qa/ONDEVICE-P1.md`).

## 1. Final regression (2026-12-13, one suite at a time, FC_QA_TIME_FACTOR=4)
| Suite | Command | Pass | Fail | Skip |
|---|---|---:|---:|---:|
| QA integration + perf | `pytest tests/integration tests/perf` | 328 | 1 (fixed, see below) | 2 |
| Offline | `pytest -m offline backend/tests tests/integration` | 257 | 0 | 2 |
| E2E + a11y (Chromium, landscape and portrait, built SPA, axe) | `npm --prefix tests/e2e test` | 54 | 0 | 0 |
| Static QA checks re-run after v0.6 edits (`test_us007_us008_static.py`) | pytest | 34 | 0 | 0 |
The one failure (`test_t005_s01_admin_mode_is_not_an_admin_session`) was a test defect: it treated `adminDiagnostics` (contract: kioskClient or adminSession) as an admin-only call. Test corrected; it passes in the offline run and a focused rerun. Backend's own suite (reported by backend-engineer): 163 passed, 1 skipped; `-m security` 39 passed. Skips: T-002-S03 (POSIX file modes, Pi) and the `createAdminSession` 415 check (US-094, P3).
Performance (dev PC): WebSocket publish to receipt p95 1.3 ms, max 1.4 ms (limit 200 ms and 1 s); mode.changed well within 100 ms; 1-minute inactivity smoke returned at 60 s +/- 5 s (A-16).

## 2. Acceptance-criteria coverage (120 original scenarios + new T-007-F08 = 121)
| Story | Scenarios | Automated, passing | Owner test (QA has not re-run) | On-device, not run | Deferred |
|---|---:|---:|---:|---:|---:|
| US-001 Backend skeleton | 23 | 23 | 0 | 0 | 0 |
| US-002 SQLite schema | 9 | 9 | 0 | 0 | 0 |
| US-003 Kiosk shell | 8 | 6 | 2 (T-003-F01, S01: lint/tree, FE) | 0 | 0 |
| US-004 WebSocket bus | 13 | 12 | 1 (T-004-F03 resync, FE Vitest) | 0 | 0 |
| US-005 Mode state machine | 12 | 12 (T-005-F07: owner tests re-run by QA 2026-12-13) | 0 | 0 | 0 |
| US-006 Inactivity return | 8 | 7 (T-006-F03: owner test re-run by QA 2026-12-13) | 0 | 0 | 1 (T-006-F04, P4) |
| US-007 systemd, install (+F08 maintenance) | 16 | 13 (static halves) | 0 | 4 (F02, F03, F06, F07) | 0 |
| US-008 Kiosk launcher | 8 | 5 (static) | 0 | 3 (F03, F04, S04) | 0 |
| US-009 Hardware mocks | 8 | 5 | 1 (T-009-F04 interface inventory, BE) | 2 (F05, F06) | 0 |
| US-010 Integration guardrail | 7 | 6 | 0 | 1 (S01 tcpdump) | 0 |
| US-011 Secrets and exposure | 9 | 8 | 0 | 1 (F02 file modes; v0.6 wording root:fc 0640) | 0 |
Automated and passing is counted per scenario ID; hybrid rows count as passing for their static or black-box half only. The "owner test" rows are claimed by backend/frontend in-package tests; QA did not independently execute them and does not count them as QA-verified. Sub-parts that activate later: night-window targets (P4), PIN pad and admin sessions (P3), reminder_alert black-box (P3).

## 3. Bugs
| Bug | Severity | Story | Owner | Status |
|---|---|---|---|---|
| BUG-001 backend did not start (route inventory vs FastAPI included router; hid config errors) | Critical | US-001 | backend-engineer | Verified |
| BUG-002 prod served SPA 200 on /docs, /redoc, /openapi.json; unmounted dev routes answered 405 | Medium | US-001, US-009 | backend-engineer | Verified |
| BUG-003 `GET /api/v1/admin/diagnostics` (tagged P1) returned 404 | Medium | US-007 | backend-engineer | Verified |
| BUG-004 binary WS frame closed `/ws` with 1000 instead of being dropped | Low | US-004 | backend-engineer | Verified |
| BUG-005 mouse cursor visible over Mode/Home/Settings buttons (UAT U-4) | Low | US-003 | frontend-engineer | Verified |
Open Critical/High: **0**. Several early "failures" were QA harness defects (new HTTP client per call costing about 1 s, Host header not following the configured port, pong not sent, config overwritten between prepare and spawn) and were fixed in the suite, not filed.
Backend change noted since the last run: startup refuses deployment/secret keys in `settings.yaml` and any non-empty `FC_ALLOWED_HOSTS`/`FC_ALLOWED_ORIGINS` (SEC-102..106). The QA harness sets neither; regression above ran with it.

## 4. Deferred on-device rows (no Pi available; see `docs/qa/ONDEVICE-P1.md`)
RUNBOOK section 4 checks **1 to 25** (clean install and re-run, systemd-analyze <= 4.5 on systemd 252, fc-voice denial, five service users, crash recovery of backend/voice/Chromium, watchdog, boot time 60 s (Pi 5) or 90 s (Pi 4), LAN scan, SSH off, tcpdump, USB-keyboard escape, URL allow-list, `chrome://policy`, 60-minute no-blanking, backend-masked boot, fc-decode, Ollama bind, units verify, labwc, read-only temp dirs, env files root-owned 0640, `input` group, first-user sudo and sysrq, maintenance boot) plus GPIO-chip-failure and optional-device-absent smoke on hardware. Scenarios: T-007-F02/F03/F06/F07/F08(device part), T-008-F03/F04/S04, T-009-F05/F06, T-010-S01, T-011-F02, T-002-S03. Static halves of these pass in CI-style tests.

## 5. Known gaps
- **Mutation checks** (TEST-PLAN 2.1: weaken a control in a scratch copy and confirm the security test fails) have **not** been done for the new tests.
- **reminder_alert** has no black-box path in P1 (ADR-028 D5): covered only by backend in-process and frontend Vitest tests; E2E and QA coverage start in P3 (US-023, US-024).
- Not verified by QA: frontend Vitest, `T-003-S01` raw-HTML lint, and the `useWebSocket` resync unit test (frontend-engineer's).
- A live fake-Ollama row of the health table (mock + Ollama running -> `ok`) is not automated.
- Tamil/Telugu font rendering assertion waits for the i18n story; the CSP/offline font origin check passes.
- `-m security` runs the backend-subprocess tests too, so the "under 30 s" criterion (T-001-S05) is not met on this PC; needs a decision with backend-engineer and solution-architect.
- `tests/integration/ruff.toml` and `tests/perf/ruff.toml` relax five lint rules for QA files only; awaiting solution-architect's decision.
- ADR-017 text says a constant `127.0.0.1:8000` allow-list; the implementation derives it from `FC_PORT`. Behaviour is safe (configured, not request-derived); the ADR wording should be aligned.
- Playwright only on Chromium; no real Pi display, touch or GPIO.

Update 2026-12-13: E2E now has 68 tests (14 added for BUG-005 cursor regression; cursor check run on port 8100: 16 of 16 targeted tests passed; full E2E was 54 of 54 before the addition).

## 7. Post-fix E2E and mutation check (2026-12-18, port 8100, rebuilt dist)
- Full E2E, fresh build: 68 passed (3.0 min).
- Mutation check for BUG-005: with `cursor: none !important` temporarily removed from `frontend/src/index.css` and dist rebuilt, all 16 targeted tests (T-003-F02 plus the per-mode cursor tests, both orientations) **failed**, so the regression check detects the defect. The file was restored byte-for-byte (compared with the saved copy) and uat-specialist re-ran UAT-17 successfully.
- Full E2E on the restored code and rebuilt dist, first attempt: 67 passed, 1 failed (axe photo_frame, portrait: `screen-photo_frame` not visible within the 30 s test timeout; the run took 17 min because the PC was under load). Cause: the a11y spec did not reset mode and clock before each test, which is a test-isolation defect, not a product defect. I added a `beforeEach` (clock offset 0, go home).
- Full E2E after that fix: **68 passed, 0 failed, 0 skipped** (2.3 min), restored code, port 8100.
- The mutation-check gap is closed for the cursor test only; other security tests are still unmutated (section 5).
