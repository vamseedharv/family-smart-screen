# Phase 1 code and architecture-conformance review (US-001..US-011)
Reviewer: solution-architect · Date: 2026-12-13 · Scope: uncommitted working tree, branch `feat/phase-1-scaffold`: `backend/`, `frontend/`, `scripts/`, `systemd/`, `.github/`, `tests/`
Baseline: ARCHITECTURE v0.2.2 (v0.2.3 after this review), ADR-001..ADR-028, `openapi.yaml` 0.2.1 (frozen), `websocket-events.md` v0.2.2

## Verdict
**Approve, conditional on one must-fix (M-1).** The implementation conforms to the architecture and the frozen contract. No design deviation needs rework. M-1 is a line-ending problem in one file that currently turns the lint gate red. Once it is fixed and the gates are green, Phase 1 has no open architecture must-fix items.

## What was checked
| Area | Result |
|---|---|
| Contract conformance | The mounted routes equal the 14 P1 operations in `openapi.yaml` (`simUtterance` is P5 and correctly absent) (same paths, methods and schemes; the 4 `x-dev-only` routes are mounted only by `dev_surfaces_enabled`). `ModeChangeRequest` matches the contract enum and default. `/ws` and `/internal/voice` are registered with schemes. |
| Default deny (ADR-017 item 8) | `SecuredRouter.add` requires a scheme, and `enforce_route_inventory` refuses to start on any unschemed route (HTTP, WS, mounts, docs). |
| Check order (ADR-028 D1) | Host 400 → Origin 403 in the outermost middleware; auth is a route-level dependency; then `json_body` gives 415 → 413 (Content-Length, then while streaming) → 422. Routes declare no FastAPI body parameter, so 422 can never precede auth. Correct. |
| CSP and headers (ADR-028 D2, SEC-20) | `deny.py` CSP is byte-identical to D2; nosniff, Referrer-Policy, Permissions-Policy on every response including denials and 500s; `Cache-Control: no-store` on `/api`. Docs and OpenAPI off unless dev surfaces are on. The dist check passes (no inline script or style). |
| WebSocket (ADR-005, D3, D4) | Snapshot-first is registered and queued in one synchronous step; 256-frame queue with disconnect on overflow; 8-client cap reserved synchronously before `await`; denials are HTTP denial responses with problem bodies; `ui.activity` window per D4 is not counted as invalid; 20 invalid frames per minute → 1008; > 64 KB → 1009; 45 s silence watchdog. |
| Voice IPC (SEC-06, SEC-01d) | Loopback + Bearer header only (query token refused); `hmac.compare_digest`; middleware rejects any `Origin`; one connection, replaced with a WARNING. |
| ModeManager (ADR-006) | Transition table, push/pop stack (max 3), alert pre-emption and exemption, 409 codes, media suspension and admin-exit listeners match §6.1 and A-21. |
| Health (ADR-028 D8) | `overall()` implements the rule exactly; non-loopback callers get `{status}` only. |
| Config (ADR-009) | Layering, `extra="forbid"`, SecretStr, the effective-config log view and startup refusals (bind, P11-only allow-lists, Fernet key, token length and placeholders, identical secrets, dev under systemd or pi, `FC_LOG_CONTENT` in prod) are present. `.env.example` covers every `FC_*` field. |
| Persistence (ADR-003, ADR-027, D6) | WAL + `synchronous=FULL` + FKs; DB 0600 and data dir 0700. 0001 is REQ §6 verbatim plus the `night_settings` row; 0002 has the X3/X5/X6/X8/X9 types, CHECKs, UNIQUE `photo_folders.path`, indexes and backfill as specified; `photos` is recreated in batch mode. Up/down/up, drift and SIGKILL tests exist. |
| Integrations and egress (ADR-011, D7) | Eight specs, `integrations.<name>.enabled`, WARNING `integration <name> not available`, reasons `not_approved`/`not_installed`/`not_enabled`, empty `egress_hosts` while disabled, `OutboundHttp` guard; `HF_HUB_OFFLINE` is set. |
| systemd and install (ADR-018, SEC-101) | Five users; `backend.env` `root:fc` 0640 and `voice.env` `root:fc-voice` 0640; uvicorn flags `--no-proxy-headers --ws-max-size 65536 --limit-concurrency 64 --timeout-keep-alive 5`; `IPAddressDeny=any` plus localhost; full sandbox set; `Type=notify` + `WatchdogSec`. |
| CI (ADR-015, ADR-025) | Gates on ubuntu, windows and aarch64; `scripts/tests`; E2E; OpenAPI validation; gitleaks, semgrep, pip-audit, npm audit with pinned and hashed tool requirements; `systemd-analyze verify`; shellcheck; nft check. Actions are pinned by SHA. |
| Frontend | No remote URLs, no raw HTML, `X-FC-Client` on every call, reconnect backoff and resync on a new `boot_id` or a backwards `seq`, throttled `ui.activity`, double-submit guard; the Admin long-press sends `reason: touch`. |

## Findings

### Must-fix
| ID | Owner | Finding | Fix |
|---|---|---|---|
| M-1 | frontend-engineer | `frontend/vite.config.ts` has CRLF line endings, so `prettier --check` (gate `npm --prefix frontend run lint`) fails. `.gitattributes` would normalise it at commit time, but the gate runs on the working tree. | `npx prettier --write vite.config.ts` (or save as LF), then re-run the lint gate. |

### Nice-to-have (track; none blocks Gate 2)
| ID | Owner | Finding | Suggestion |
|---|---|---|---|
| N-1 | devops-engineer | `systemd/backend.service` header comment still says `backend.env (0600 fc)`; the `install.sh` dry-run message (line ~309) says `0600 fc` / `0600 fc-voice`. The code is already `root:<svc>` 0640. | Update both texts to `root:fc 0640` / `root:fc-voice 0640` (SEC-101). |
| N-2 | devops-engineer | `install.sh` keeps an existing `FC_PORT` value, but the unit and `kiosk.sh` are fixed to 8000; a different value would make every request 400 (fails closed, but confusing). | Always write `FC_PORT=8000` (ADR-017 amendment of 2026-12-13). |
| N-3 | devops-engineer | No CI job runs Python **3.11**, the Bookworm runtime (ARCHITECTURE §3: tested on 3.11 and 3.13). Static checks target 3.11 and no 3.12-only features were found, so the risk is low. | Run the `gates-aarch64` job (or one ubuntu matrix leg) with `uv sync --frozen --python 3.11`. |
| N-4 | devops-engineer | The named `pytest -m offline` and `-m security` runs (US-001 / TEST-PLAN acceptance commands) are not separate CI steps; they only run inside the main selection. | Add one CI step running both by name (it also guards against an empty selection). |
| N-5 | devops-engineer | `install.sh` migrates without first taking a DB backup when a DB already exists (ARCHITECTURE §4.5). This matters from the first re-install or update. | Call `backup.sh` (or `VACUUM INTO`) before `alembic upgrade` when `family.db` exists. Required before `update.sh` ships. |
| N-6 | devops-engineer / qa-engineer | `scripts/dev/run.sh` and `tests/e2e/support/backend.mjs` start uvicorn without the prod flags `--ws-max-size 65536 --limit-concurrency 64 --timeout-keep-alive 5`. The app enforces 64 KB frames itself, so behaviour matches, but dev and E2E are not prod-identical. | Pass the same flags. |
| N-7 | backend-engineer | 57 line `noqa` directives (20 × E501, 12 × PLC0415, 5 × B008, ...). All reviewed and justified. | Configure `extend-immutable-calls = ["fastapi.Depends"]` and remove the B008 directives in the same change (otherwise RUF100 fires); wrap long docstrings instead of E501 directives; no blanket `--add-noqa` (ADR-028 D13). |
| N-8 | backend-engineer | Starlette TestClient `httpx` deprecation warning in every run. | One exact `filterwarnings` entry matching that message (ADR-028 D13). |
| N-9 | backend-engineer | The kiosk auth dependency marks activity before content-type and schema validation, so a rejected (415/422) state-changing kiosk call still resets the inactivity timer. | Acceptable (it is still a user action); optionally move `touch()` after a successful handler. |
| N-10 | backend-engineer | `settings.timezone` defaults to the literal `Asia/Kolkata`; ARCHITECTURE §4.3 says "default from the OS, fallback Asia/Kolkata". | Read the OS zone (`tzlocal`) first, from P3 when reminders need it. |
| N-11 | backend-engineer | After an alert pre-empts kiosk Admin, `resolve_alert` returns to the **base** mode (`night` at night); websocket-events §5 says `photo_frame`. | The base mode is the better behaviour; I will align the doc wording in the P3 review (US-094) unless product-owner objects. |
| N-12 | qa-engineer | `tests/e2e/specs/us003-a11y.spec.ts`, `tests/e2e/support/fixtures.ts` and `tests/integration/test_us007_us008_static.py` have CRLF line endings (not gate-checked today). | Save as LF. |
| N-13 | frontend-engineer | Tamil/Telugu fonts are not bundled. | Deferred to P3 per ADR-028 D13 (`@fontsource` Noto Sans Tamil/Telugu); not a P1 defect. |

## Rulings requested by the lead (recorded in ADR-028 D11–D13 and the ADR-017 amendment)
1. **SEC-106**: **accepted as implemented**. Keep the contract enum (no 422, no enum change, no new ADR beyond ADR-028 D11). Kiosk-supplied `voice`/`button`/`admin` are recorded as `touch`; server reasons come only from server channels. The frontend already sends `touch` for the Admin long-press.
2. **noqa directives**: **accepted for P1** (all justified). From now on each new directive names its rule and a reason, and blanket `--add-noqa` is not allowed. Clean-up of B008 and E501 per N-7.
3. **httpx deprecation**: **filterwarnings** with an exact message match. `httpx2` is not added now.
4. **QA ruff relaxations**: **accepted** (they extend the root config, `S` rules stay on).
5. **`ui.media` before P8**: **accepted** (in the frozen frame catalogue, kiosk-only, can only suspend the timer). P8 accepts the frame path.
6. **Inactivity reset**: **accepted**: buttons, `ui.activity`, voice, and state-changing kiosk REST calls; never GETs. ARCHITECTURE §6.1 rule 6 is amended. product-owner should align the US-006 note.
7. **`-m security` with subprocess tests**: **accepted** while the run stays < 30 s (measured 2.9 s; 51 tests). Each subprocess test needs a free port, a tmp dir and a timeout; if the budget is exceeded, move them to `tests/integration` with the `security` marker.
8. **Fonts**: **defer** bundling to P3 (first Tamil/Telugu text). Bundle with `@fontsource` then; system fonts are not acceptable (the image has no Indic fonts).
9. **Host port**: **amend the ADR, keep the code**. The allow-list uses the configured `FC_PORT`, still built from configuration only; the device is fixed at 8000 (N-2).
10. **Gates**: **leave `scripts/tests` to CI** (already there). Vitest `maxWorkers: 2` is accepted.

## Doc updates made in this review
- SEC-101 ownership (`root:<svc>` 0640) in ARCHITECTURE (§2 diagram, §6.13, §6.16 SEC-23, §9.1), ADR-018, ADR-009 and ADR-014.
- ARCHITECTURE v0.2.3: §4.5 (no `ExecStartPre` migration; backup-then-migrate in install/update) and §6.1 rule 6.
- ADR-017 amendment (configured port).
- ADR-028 D11–D13.

## Quality gates (run 2026-12-13, after the Defender exclusions; line 4 ran `backend/tests` only because QA was running `tests/integration` at the time)
| # | Gate | Result | Time |
|---|---|---|---|
| 1 | `uv run --frozen ruff check .` | pass | 0 s |
| 2 | `uv run --frozen ruff format --check .` | pass | 0 s |
| 3 | `uv run --frozen python -m mypy backend` | pass | 1 s |
| 4 | `uv run --frozen python -m pytest -q -m "not hardware and not models and not device" backend/tests` | pass (176 passed, 1 skipped: POSIX permission bits on Windows) | 10 s |
| 5 | `npm --prefix frontend run lint` | **FAIL**: Prettier, `vite.config.ts` (M-1) | 13 s |
| 6 | `npm --prefix frontend run typecheck` | pass | 3 s |
| 7 | `npm --prefix frontend run test -- --run` | pass | 9 s |
| 8 | `npm --prefix frontend run build && node frontend/scripts/check-dist.mjs` | pass | 2 s |
| | **Total** | 7/8 pass | **40 s** (was ~21 min before the exclusions) |
