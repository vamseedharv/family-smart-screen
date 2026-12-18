#!/usr/bin/env bash
# Run the whole stack locally: backend (mock hardware, 127.0.0.1:8000) + Vite dev server
# (localhost:5173). Ctrl+C stops both. Windows-native twin: run.ps1.
#
#   bash scripts/dev/run.sh [--backend-only] [--frontend-only] [--no-migrate] [--no-reload]
#
# Frontend: http://localhost:5173   API: http://127.0.0.1:8000
# shellcheck source-path=SCRIPTDIR
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../lib/common.sh
. "$SCRIPT_DIR/../lib/common.sh"
# shellcheck source=with-tools.sh
. "$SCRIPT_DIR/with-tools.sh"
export FC_LOG_TAG=run

ROOT="$(fc_repo_root)"
cd "$ROOT"

BACKEND=1
FRONTEND=1
MIGRATE=1
RELOAD=--reload
for a in "$@"; do
  case "$a" in
    --backend-only) FRONTEND=0 ;;
    --frontend-only) BACKEND=0 ;;
    --no-migrate) MIGRATE=0 ;;
    --no-reload) RELOAD= ;;
    -h | --help)
      sed -n '2,8p' "${BASH_SOURCE[0]}"
      exit 0
      ;;
    *) fc_die "unknown option: $a" ;;
  esac
done

[ -f .env ] || fc_die ".env missing. Run: bash scripts/dev/setup.sh"

# Load .env without echoing it (values are secrets).
set -a
# shellcheck disable=SC1091
. ./.env
set +a
# Dev defaults: only fill what .env left unset. Never a LAN bind (SEC-04).
export FC_ENV="${FC_ENV:-dev}"
export FC_HARDWARE__PROFILE="${FC_HARDWARE__PROFILE:-mock}"
export FC_BIND_HOST="${FC_BIND_HOST:-127.0.0.1}"
export FC_PORT="${FC_PORT:-8000}"
case "$FC_BIND_HOST" in
  127.0.0.1) ;;
  *) fc_die "FC_BIND_HOST must be 127.0.0.1 in dev (got '$FC_BIND_HOST')." ;;
esac

PIDS=()
kill_tree() {
  local pid="$1" w
  if command -v taskkill >/dev/null 2>&1 && [ -r "/proc/$pid/winpid" ]; then
    w="$(cat "/proc/$pid/winpid")"
    taskkill //F //T //PID "$w" >/dev/null 2>&1 || true
  else
    kill "$pid" 2>/dev/null || true
  fi
}
cleanup() {
  trap - EXIT INT TERM
  for p in "${PIDS[@]:-}"; do [ -n "$p" ] && kill_tree "$p"; done
}
trap cleanup EXIT INT TERM

if [ "$BACKEND" -eq 1 ]; then
  if [ "$MIGRATE" -eq 1 ] && [ -f backend/db/alembic.ini ]; then
    fc_info "alembic upgrade head"
    uv run --frozen alembic -c backend/db/alembic.ini upgrade head
    if [ -f backend/db/seed.py ] || [ -f backend/db/seed/__init__.py ]; then
      fc_info "dev seed"
      uv run --frozen python -m backend.db.seed
    fi
  fi
  fc_info "backend: http://127.0.0.1:${FC_PORT}  (FC_ENV=$FC_ENV, hardware=$FC_HARDWARE__PROFILE)"
  # shellcheck disable=SC2086  # $RELOAD is empty or a single flag
  uv run --frozen uvicorn backend.app.main:app $RELOAD --host 127.0.0.1 --port "$FC_PORT" --no-proxy-headers \
    --ws-max-size 65536 --limit-concurrency 64 --timeout-keep-alive 5 &
  PIDS+=("$!")
fi

if [ "$FRONTEND" -eq 1 ]; then
  fc_info "frontend: http://localhost:5173"
  npm --prefix frontend run dev -- --host localhost &
  PIDS+=("$!")
fi

# Exit when either child exits (Bash 4.3+ `wait -n`; Git Bash and Linux have it).
wait -n || true
fc_warn "a process exited; stopping the rest"
