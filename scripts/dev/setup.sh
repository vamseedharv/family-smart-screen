#!/usr/bin/env bash
# One-command local dev setup (Linux / macOS / Git Bash on Windows). Windows-native twin: setup.ps1.
#
#   bash scripts/dev/setup.sh [--skip-python] [--skip-frontend]
#
# Checks Python >= 3.11, uv and Node >= 20, installs locked dependencies (uv sync --frozen,
# npm ci), and creates a gitignored .env from .env.example with generated dev secrets.
# It never downloads ML models and never contacts anything except the package indexes.
# shellcheck source-path=SCRIPTDIR
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../lib/common.sh
. "$SCRIPT_DIR/../lib/common.sh"
# shellcheck source=with-tools.sh
. "$SCRIPT_DIR/with-tools.sh"
export FC_LOG_TAG=setup

ROOT="$(fc_repo_root)"
cd "$ROOT"

SKIP_PYTHON=0
SKIP_FRONTEND=0
for a in "$@"; do
  case "$a" in
    --skip-python) SKIP_PYTHON=1 ;;
    --skip-frontend) SKIP_FRONTEND=1 ;;
    -h | --help)
      sed -n '2,9p' "${BASH_SOURCE[0]}"
      exit 0
      ;;
    *) fc_die "unknown option: $a" ;;
  esac
done

# ---- 1. prerequisites ------------------------------------------------------------------
command -v uv >/dev/null 2>&1 ||
  fc_die "uv not found. Install it (Windows: winget install astral-sh.uv; Linux/macOS: your package manager or https://docs.astral.sh/uv/getting-started/installation/) and re-run."
fc_info "uv: $(uv --version)"

# uv knows about the Windows py launcher, system Pythons and its own managed ones.
if ! PY_FOUND="$(UV_PYTHON_DOWNLOADS=never uv python find '>=3.11' 2>/dev/null)"; then
  fc_die "Python >= 3.11 not found. Install Python 3.11-3.13 (Windows: winget install Python.Python.3.13) or run 'uv python install 3.12', then re-run."
fi
fc_info "python: $PY_FOUND"

if [ "$SKIP_FRONTEND" -eq 0 ]; then
  command -v node >/dev/null 2>&1 ||
    fc_die "Node.js not found. Install Node 20+ LTS (Windows: winget install OpenJS.NodeJS.LTS) and re-run."
  NODE_MAJOR="$(node --version | sed -E 's/^v([0-9]+).*/\1/')"
  [ "$NODE_MAJOR" -ge 20 ] || fc_die "Node >= 20 required, found $(node --version)."
  fc_info "node: $(node --version)"
fi

# ---- 2. .env with generated secrets ----------------------------------------------------
umask 077
if [ ! -f .env ]; then
  if [ -f .env.example ]; then
    cp .env.example .env
    fc_info "created .env from .env.example"
  else
    : >.env
    fc_warn ".env.example not found yet; created a minimal .env"
  fi
fi
chmod 600 .env 2>/dev/null || true

for key in FC_SECRET_KEY FC_INTERNAL_TOKEN; do
  cur="$(fc_env_get .env "$key")"
  if fc_is_placeholder "$cur"; then
    if [ "$key" = FC_SECRET_KEY ]; then fc_env_set .env "$key" "$(fc_gen_fernet_key)"; else fc_env_set .env "$key" "$(fc_gen_token)"; fi
    fc_info "generated $key"
  fi
done
# Dev-safe defaults; only added when the file does not define them.
[ -n "$(fc_env_get .env FC_ENV)" ] || fc_env_set .env FC_ENV dev
[ -n "$(fc_env_get .env FC_BIND_HOST)" ] || fc_env_set .env FC_BIND_HOST 127.0.0.1
[ -n "$(fc_env_get .env FC_HARDWARE__PROFILE)" ] || fc_env_set .env FC_HARDWARE__PROFILE mock
chmod 600 .env 2>/dev/null || true

# ---- 3. dependencies (locked) ----------------------------------------------------------
if [ "$SKIP_PYTHON" -eq 0 ]; then
  if [ -f pyproject.toml ]; then
    fc_info "uv sync --frozen"
    uv sync --frozen
  else
    fc_warn "pyproject.toml not present yet (scaffold pending); skipping uv sync"
  fi
fi

if [ "$SKIP_FRONTEND" -eq 0 ]; then
  if [ -f frontend/package-lock.json ]; then
    fc_info "npm ci (frontend)"
    npm --prefix frontend ci
  else
    fc_warn "frontend/package-lock.json not present yet (scaffold pending); skipping npm ci"
  fi
fi

fc_info "setup complete. Next: bash scripts/dev/run.sh   (Windows PowerShell: scripts\\dev\\run.ps1)"
