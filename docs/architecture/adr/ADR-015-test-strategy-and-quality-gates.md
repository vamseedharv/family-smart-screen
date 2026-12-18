# ADR-015: Test strategy, tooling and quality gates
Date: 2026-12-09 · Status: Proposed (pending Gate 1; amended 2026-12-10, T6) · Deciders: solution-architect (+ qa-engineer)

## Context
The DoD needs automated tests for every acceptance criterion, and quality gates that run in under ~5 minutes. The TaskCompleted hook runs those gates in Git Bash on Windows.

Hard rules must be *proven*:
- local-first, with no LLM and no internet (NFR-08, the `@offline` scenarios);
- zero outbound connections (US-010);
- no audio files (NFR-09);
- reminder timing (NFR-02);
- no speech overlap (NFR-17);
- WS delivery ≤ 200 ms (US-004).

Hardware and real models are not available in dev or CI.

## Options considered
1. **Mostly E2E.** Slow, flaky and hardware-dependent.
2. **A test pyramid with fakes at the ports, a small E2E layer and on-device checks.** Fast gates, with real guarantees where it matters.

## Decision
Option 2.

**Backend**:
- Tools:
  - pytest and pytest-asyncio;
  - httpx `AsyncClient`/`TestClient`, including WebSocket;
  - time-machine, as a fake clock for scheduler and speech tests;
  - pytest-socket, which blocks non-loopback sockets by default (the outbound spy);
  - fake HAL adapters, and real SQLite in a temp dir.
- Markers:
  - `offline`: Ollama down and the network blocked; this suite must pass 100 %.
  - `hardware`, `models` (real Whisper/Piper/YuNet) and `device` (on-Pi perf). These are excluded from the gates.
- The suite includes:
  - the REQ §6 schema test;
  - migration up/down/up and the ORM drift check;
  - SIGKILL durability (a subprocess test);
  - OpenAPI route conformance;
  - the forbidden-dependency check.

**Frontend**: Vitest + React Testing Library + jsdom, a mock WS server for `useWebSocket`, and axe checks on key screens.

**E2E** (qa-engineer, `tests/e2e/`): Playwright Chromium against the backend in mock mode plus the built SPA, using the dev simulator for buttons, voice and time. It runs in CI and before Gate 2, not in the per-task gates.

**Contract**: Schemathesis against `openapi.yaml`, in CI.

**On device**:
- A hardware smoke checklist for each phase.
- Perf scripts for boot time, dispatch latency and command latency, reading journald and `/admin/diagnostics`.

**Static checks**:
- ruff (lint + format) and mypy `--strict` on `backend`.
- ESLint 9 (typescript-eslint, react-hooks, jsx-a11y), Prettier and `tsc --noEmit`.

**Quality gates file**: the 9 commands in ARCHITECTURE §9.4, written at scaffold after Gate 1.

## Consequences
- Gates stay fast. Heavy and hardware tests run on demand, in CI or on the device.
- Model accuracy (TA/TE STT, Gemma answers) is measured by QA scripts on the device, not by unit tests (KPI-04).

## Amendment 2026-12-10 (T6): security tests (SEC-40, P1-B for the framework and P1 tests)
Added to the backend and frontend suites (so they run in the per-task gates):
- ruff `S` (flake8-bandit) rules on; ESLint `react/no-danger` as an error.
- **Route-auth inventory test** (SEC-02): every mounted route vs `openapi.yaml`, its scheme (`security` or `x-auth: public`), and the 401/403 behaviour without credentials; also fails if a contract operation has neither.
- **Host/Origin/CSWSH tests** (SEC-01), **Content-Type 415** and **body-size 413** tests (SEC-12, SEC-18), WS limit tests.
- **No-outbound test** (SEC-25/US-010): the full suite runs with pytest-socket blocking non-loopback sockets, plus a test that `HF_HUB_OFFLINE` is set and model loaders get explicit local paths.
- **Prod-profile surface test** (SEC-20, SEC-21): `/docs`, `/openapi.json` and every `x-dev-only` route return 404 under the prod profile; `frontend/dist` has no `/dev` route.
- **Secret-log canary** (US-011, SEC-22), placeholder-secret refusal and bind refusal (`0.0.0.0`, `::`) tests (SEC-04, SEC-23).
- **No audio-write check** (SEC-35a) and **kiosk forbidden-flag check** (SEC-26) as lint-style tests over the repo.
- From P2: path-traversal suite (SEC-16) and malicious-image corpus (SEC-15). From P3: lockout and PIN policy tests (SEC-09/10). From P6: red-team set (SEC-28).
- On device (not in gates): `ss -tlnp`, `systemd-analyze security`, file-mode checks (US-092).
- CI scans (proposed to devops; ADR-025): gitleaks, semgrep, pip-audit, npm audit.
The proposed gates file is in ARCHITECTURE §9.4 (v0.2).

## Amendment 2026-12-10 (scaffold, ADR-028 D10)
- `time-machine` is **not used**: Windows Application Control on the dev PC blocks its native extension. Time is injected through a `Clock` port in `backend/app/` (the port the `simClock` dev hook drives); tests pass a fake clock.
- pytest-socket runs with `--allow-hosts=127.0.0.1,::1` (in `pyproject.toml` addopts) and without `--disable-socket`, because asyncio on Windows needs a loopback `socketpair`. Every non-loopback connect still fails the test.
- Python tools run as modules in the gates and docs (`python -m pytest`, `python -m mypy`), because the venv console-script launchers are blocked on the dev PC. Install uses `uv sync --frozen --compile-bytecode`.
- The gate file runs the main pytest selection **once** (it contains every `offline` and `security` test). The named `-m offline` and `-m security` runs stay the acceptance commands (US-001, TEST-PLAN §3.2/3.3) and run in CI and QA runs, not in the per-task gates; see ARCHITECTURE §9.4.
