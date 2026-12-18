# Family Companion

A local-first smart family screen for a Raspberry Pi 5: photo frame, reminders, voice questions, music and video, quizzes and a night clock, in English, Tamil and Telugu. It runs entirely on the device; every cloud integration is off until a human approves it.

Where to read more: product requirements `docs/prd/PRD.md`, backlog `docs/backlog/BACKLOG.md`, architecture `docs/architecture/ARCHITECTURE.md` (+ ADRs), API contract `docs/architecture/api/openapi.yaml`, threat model `docs/security/THREAT-MODEL.md`.

## Develop on your PC (Windows 11, Linux, macOS)

Prerequisites: Git (Git Bash on Windows), [uv](https://docs.astral.sh/uv/), Python 3.11 to 3.13, Node.js 20 or newer (24 LTS recommended).

```powershell
winget install astral-sh.uv OpenJS.NodeJS.LTS Python.Python.3.13     # Windows, once
```

| Step | Windows (PowerShell) | Linux / macOS / Git Bash |
|---|---|---|
| Set up (deps, `.env`) | `powershell -ExecutionPolicy Bypass -File scripts\dev\setup.ps1` | `bash scripts/dev/setup.sh` |
| Run everything | `powershell -ExecutionPolicy Bypass -File scripts\dev\run.ps1` | `bash scripts/dev/run.sh` |

- `setup` checks Python, uv and Node, runs `uv sync --frozen` and `npm ci` (lockfiles only), and creates a gitignored `.env` from `.env.example` with freshly generated `FC_SECRET_KEY` and `FC_INTERNAL_TOKEN` (restricted permissions). Re-running keeps existing secrets. It never downloads ML models.
- `run` starts the backend (mock hardware profile, `127.0.0.1:8000`, auto-reload) and the Vite dev server (`localhost:5173`), applies migrations and the dev seed first, and stops both on Ctrl+C. Open <http://localhost:5173>; the API is at <http://127.0.0.1:8000>. Options: `--backend-only`, `--frontend-only`, `--no-migrate`, `--no-reload` (PowerShell: `-BackendOnly` and so on). `run.sh` needs Bash 4.3 or newer (Git Bash and Linux are fine; on macOS use Homebrew bash).
- Git Bash with uv or Node installed but not on `PATH` (the usual winget + fnm situation)? Prefix any command with the wrapper: `bash scripts/dev/with-tools.sh uv run --frozen pytest -q`. It looks in the standard locations and then runs your command; `source scripts/dev/with-tools.sh` fixes `PATH` for the current shell. Override with `FC_UV_DIR` / `FC_NODE_DIR`.
- The dev servers only ever bind to loopback. Do not set `OLLAMA_HOST=0.0.0.0` on Windows if you run Ollama for P6 work.

### Test, lint, build

| What | Command |
|---|---|
| All quality gates (same list CI runs) | `bash scripts/ci/run-gates.sh` (reads `.claude/quality-gates.txt`) |
| Backend unit tests | `uv run pytest backend/tests/unit -q` |
| Integration tests | `uv run pytest backend/tests/integration tests/integration -q` |
| Frontend tests | `npm --prefix frontend run test -- --run` |
| Lint, format, types | `uv run ruff check . && uv run ruff format --check . && uv run mypy backend` and `npm --prefix frontend run lint && npm --prefix frontend run typecheck` |
| Build the frontend | `npm --prefix frontend run build` (output `frontend/dist`) |
| Ops scripts, unit files, firewall rules | `bash scripts/ci/run-pinned.sh scripts/ci/requirements/pytest.txt python -m pytest -c scripts/tests/pytest.ini scripts/tests -q` (add `-m "not slow"` for the fast half) |
| Shell lint | `shellcheck -x scripts/*.sh scripts/*/*.sh` (CI runs it; install it with your package manager) |

The ops tests drive `scripts/install.sh` in `--dry-run` and `--destdir` (stage) modes and `scripts/kiosk.sh` with stub `curl` and `chromium-browser` programs, so they need neither root nor a Pi. On Windows each process spawn is slow, so the stage tests take a few minutes.

### Docker Compose?

Not used. There are no external services to containerise: SQLite is a file, Ollama runs natively (optional), and the device runs systemd units directly (ADR-001, ADR-018). The OWNERSHIP map keeps `Dockerfile*` and `docker-compose*` as "not planned".

## Install on the Raspberry Pi

Target: **Raspberry Pi OS Bookworm 64-bit** (human decision Q25), Raspberry Pi 5 with 8 GB. Do this at the device with a keyboard: SSH is disabled by decision (Q24) and the installer keeps it disabled.

1. On your PC build the frontend: `npm --prefix frontend ci && npm --prefix frontend run build`. (There is no Node.js on the device: it installs the prebuilt bundle.)
2. Copy the repository, including `frontend/dist`, to the Pi (USB stick or the SD card's boot partition), for example to `~/family-companion`.
3. Make sure the Pi OS first user has a strong password (keep it offline): the installer removes that user's passwordless sudo and refuses to run otherwise. On the Pi: `sudo bash scripts/install.sh --frontend-dist ~/family-companion/frontend/dist` (or leave out the flag when `frontend/dist` sits next to `scripts/`).
4. `sudo reboot`. The device boots straight into the kiosk.

`install.sh` is idempotent (safe to re-run) and does, in order: apt packages from the signed Raspberry Pi OS repositories; **five service users** (`fc`, `fc-voice`, `fc-kiosk`, `fc-decode`, `ollama`; none has a login shell, a password or sudo, and nothing runs as the Pi's first user); directories with strict modes; the application under `/opt/family-companion` (root-owned); a Python environment from the lockfile with hash checking (`uv sync --frozen`, uv itself from a hash-pinned requirement); generated secrets in `/etc/family-companion/backend.env` and `voice.env` (mode 600, the voice file holds only the internal token); systemd units, Chromium managed policy, labwc kiosk config and the nftables ruleset; Ollama from a pinned, SHA-256-verified release (skipped with a warning until `scripts/models.lock` is pinned); the database migration; SSH disabled and masked; nftables default-drop for IPv4 and IPv6; services enabled. No installer is ever piped from the network into a shell. Options: `--help`.

Preview without changing anything: `bash scripts/install.sh --dry-run`. Stage into a directory: `bash scripts/install.sh --destdir /tmp/stage --frontend-dist <dir>`.

Operations (what to check on the device, update, rollback, maintenance without SSH): `docs/release/RUNBOOK.md`.

## Repository layout

| Path | What |
|---|---|
| `backend/`, `frontend/`, `config/` | Application (backend-engineer, frontend-engineer) |
| `scripts/` | `install.sh`, `kiosk.sh`, `backup.sh` (stub until P11), `dev/` (setup, run, with-tools), `ci/`, `nftables/`, `chromium/`, `labwc/`, `tests/` |
| `systemd/` | Unit files, Ollama drop-in, tmpfiles and logind config |
| `.github/` | CI workflow, Dependabot, PR template, scan allow-lists |
| `docs/` | PRD, backlog, architecture, security, QA, UAT, release |

## CI

`.github/workflows/ci.yml` runs, on every pull request: the quality gates from `.claude/quality-gates.txt` (Ubuntu and Windows, plus aarch64 on public repositories), the ops-script tests, an E2E smoke job (once `tests/e2e` exists), OpenAPI validation, gitleaks, semgrep, pip-audit, npm audit, shellcheck, `systemd-analyze verify` and an nftables syntax check. Nothing in CI deploys, publishes or pushes.
