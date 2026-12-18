# Project: <PRODUCT NAME>

> Shared brief for the human and every agent on the team. Every teammate loads this file automatically.
> Sections marked *(owner fills)* are filled in during the first phases.

## Product summary *(product-owner fills)*
- **What**: <one-paragraph description>
- **For whom**: <primary personas>
- **MVP goal**: <the single outcome the MVP must prove>
- Full details: `docs/prd/PRD.md`, backlog: `docs/backlog/BACKLOG.md`

## Tech stack & commands *(solution-architect + devops-engineer fill)*
Stack: Python 3.11+ (FastAPI, SQLAlchemy 2 + Alembic, APScheduler 3, SQLite) managed with **uv** at the repo root (package `backend/`); React 19 + TypeScript 5.9 + Vite 8 + Tailwind 4 + Motion in `frontend/` (npm); Playwright in `tests/e2e/` (QA). Layout per REQ §10 (no `src/`). Run everything from the repo root.
Windows dev PC: uv and Node may be off `PATH`; Python tools run as `python -m ...` (Application Control blocks venv launchers); set `UV_CACHE_DIR=$HOME/.cache/uv` (ARCHITECTURE §9.3, ADR-028 D10).

| Purpose | Command |
|---|---|
| Install deps | `uv sync --frozen --compile-bytecode` and `npm --prefix frontend ci` (E2E: `npm --prefix tests/e2e ci`) |
| DB migrate + seed | `uv run --frozen alembic -c backend/db/alembic.ini upgrade head` then `uv run --frozen python -m backend.db.seed` (from US-002) |
| Run app locally | `uv run --frozen python -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000 --no-proxy-headers` and `npm --prefix frontend run dev` (frontend URL: <http://localhost:5173>, API: <http://localhost:8000>) |
| Unit tests | `uv run --frozen python -m pytest -q backend/tests/unit` and `npm --prefix frontend run test -- --run` |
| Integration tests | `uv run --frozen python -m pytest -q backend/tests/integration tests/integration` |
| Offline / security suites | `uv run --frozen python -m pytest -q -m offline backend/tests tests/integration` · `uv run --frozen python -m pytest -q -m security backend/tests` |
| E2E tests | `npm --prefix tests/e2e run install:browsers` (once), then `npm --prefix tests/e2e test` |
| Lint / format / type-check | `uv run --frozen ruff check .` · `uv run --frozen ruff format --check .` · `uv run --frozen python -m mypy backend` · `npm --prefix frontend run lint` (ESLint + Prettier) · `npm --prefix frontend run typecheck` |
| Build | `npm --prefix frontend run build` then `npm --prefix frontend run test:dist` |
| Regenerate API types | `npm --prefix frontend run gen:api` |
| Quality gates | every line of `.claude/quality-gates.txt` (run by the TaskCompleted hook) |

Architecture: `docs/architecture/ARCHITECTURE.md` · API contract: `docs/architecture/api/openapi.yaml` · Ownership: `docs/architecture/OWNERSHIP.md`

## The team
Teammates are always named **exactly** like their agent type, so you can message them by that name.

| Agent | Role | Owns (default; refined in OWNERSHIP.md) |
|---|---|---|
| `product-owner` | Requirements, backlog, acceptance criteria, business sign-off | `docs/prd/`, `docs/backlog/`, `docs/uat/SIGNOFF.md` |
| `solution-architect` | Architecture, contracts, scaffold, quality gates, code review | `docs/architecture/`, `.claude/quality-gates.txt`, initial scaffold |
| `backend-engineer` | APIs, business logic, data, migrations | `src/backend/` (or `server/`), backend tests |
| `frontend-engineer` | UI, components, state, a11y | `src/frontend/` (or `web/`), frontend tests |
| `qa-engineer` | Test strategy, automation, bugs, QA sign-off | `tests/e2e/`, `tests/integration/`, `docs/qa/` |
| `uat-specialist` | Business-scenario acceptance testing as the end user | `docs/uat/` (except SIGNOFF.md) |
| `security-reviewer` | Threat model, secure code review, scans | `docs/security/` |
| `devops-engineer` | Local env, CI/CD, containers, release | `infra/`, `.github/`, `scripts/`, `Dockerfile*`, `docker-compose*`, `docs/release/` |

The **lead** (the main session) coordinates. It plans, creates tasks, assigns them, unblocks people and reports to the human. It does **not** do teammates' work.

## Delivery workflow (human approval gates in **bold**)
| Phase | Command | Who | Output |
|---|---|---|---|
| 0–1 Discovery & design | `/kickoff <idea>` | product-owner, solution-architect, security-reviewer | PRD, backlog, architecture, ADRs, OpenAPI, threat model |
| **Gate 1** | human | | Approve scope & design |
| 2–3 Build & verify | `/build [stories]` | architect (scaffold), backend, frontend, devops, qa, security | Working, tested increment + QA report |
| **Gate 2** | human | | Approve for UAT |
| 4 UAT | `/uat` | uat-specialist, product-owner | UAT report + business sign-off |
| **Gate 3** | human | | Go / No-Go |
| 5 Release | `/release` | devops-engineer | Version, changelog, tag, runbook |

## Rules for every agent
1. **Read before you act**: this file, your story, and the relevant architecture and contract sections.
2. **Stay in your lane**: edit only the files you own. To change someone else's area, message the owner.
3. **Contract first**: the API follows `openapi.yaml`. Changes need an ADR and must be announced to backend, frontend and QA.
4. **Git hygiene**: one branch per story `feat/US-###-<slug>`, Conventional Commits, small commits. **Never** commit to `main`, force-push, or rewrite shared history. **Never** push or deploy without human approval.
5. **Quality gates**: a task can't be marked complete until `.claude/quality-gates.txt` passes (enforced by a hook).
6. **No secrets** in code, logs or commits. Use `.env` (gitignored) and document variables in `.env.example`.
7. **Unsure about scope?** Ask `product-owner`. **Unsure about design?** Ask `solution-architect`. Need a human decision? Tell the lead and keep working on something else.
8. **Docs are part of done**: update docs in the same task as the code.
9. **Be concise in messages** and use the handoff format:
   `DONE <task/US-id>: <summary>. Files: <paths>. Tests: <status>. Notes/risks: <list>`

## Definition of Done (story)
- [ ] All acceptance criteria are implemented and covered by automated tests
- [ ] Quality gates are green (lint, types, unit, integration, build)
- [ ] Code reviewed by `solution-architect`, with no open must-fix items
- [ ] No open Critical or High security findings for the story
- [ ] `qa-engineer` has verified it, with no open Critical or High bugs
- [ ] Docs and `.env.example` are updated
