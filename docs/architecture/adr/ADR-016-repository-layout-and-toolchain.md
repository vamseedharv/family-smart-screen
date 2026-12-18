# ADR-016: Repository layout per REQ §10; uv (root pyproject) and npm (frontend) toolchains
Date: 2026-12-09 · Status: Proposed (pending Gate 1) · Deciders: solution-architect

## Context
REQ §10 fixes this layout:
- `backend/ (app/, routers/, services/{...}, models, db, config)`
- `frontend/ (src/modes/{...}, components, hooks/useWebSocket)`
- `config/`, `scripts/`, `systemd/` and `docs/`

`CLAUDE.md` defaults to `src/backend` and `src/frontend`. Both `backend.service` and `voice.service` run Python code from `backend/`. Development is on Windows; the target is aarch64 Linux.

## Options considered
1. **`pyproject.toml` inside `backend/`, with top-level packages `app`, `routers`, `config`, `db`, `models`.** Cons: generic top-level names (`config`, `models`) collide easily, and imports are awkward.
2. **Root `pyproject.toml`, with `backend/` as the import package** (`backend.app`, `backend.services.reminders`, ...). Pros: REQ folders unchanged, unambiguous imports, one lockfile for both services.
3. Python tooling: pip + venv + pip-tools, Poetry, or **uv**. uv is fast, cross-platform and widely adopted, keeps one lockfile, supports optional extras and manages venvs.

## Decision
Option 2, with **uv**.

**Python project**:
- `pyproject.toml` and `uv.lock` sit at the root.
- Extras: `voice`, `tts`, `vision`, `pi`. A dev dependency group holds the tools.

**Node projects**:
- The frontend is a separate npm project in `frontend/` (`package-lock.json`).
- E2E is its own npm project in `tests/e2e/` (QA-owned).

**Paths**:
- REQ §10 paths **replace** the `src/backend` / `src/frontend` defaults in `CLAUDE.md`. `OWNERSHIP.md` (T4) will record this.
- Runtime data goes to `FC_DATA_DIR`: `./data` in dev (gitignored), `/var/lib/family-companion` on the Pi.
- Alembic lives in `backend/db/migrations/`.
- The systemd drop-in for Ollama is at `systemd/ollama.service.d/override.conf`.

## Consequences
- The repo root holds the Python tool config. Ownership of `pyproject.toml`/`uv.lock` must be explicit in OWNERSHIP.md. Proposed: solution-architect for structure, backend-engineer for dependencies.
- `install.sh` must install uv on the Pi, or fall back to `pip install` from an exported requirements file.
