#!/usr/bin/env bash
# Run a command from a throwaway venv whose packages come ONLY from a hash-pinned requirements
# file (pip --require-hashes semantics via uv). Replaces unpinned `uvx` / `uv run --with` (SEC-113).
#
#   bash scripts/ci/run-pinned.sh scripts/ci/requirements/semgrep.txt semgrep scan ...
#   bash scripts/ci/run-pinned.sh scripts/ci/requirements/pytest.txt python -m pytest ...
#
# Regenerate a file:  uv pip compile X.in.txt --universal --generate-hashes --python-version 3.12 -o X.txt
# shellcheck source-path=SCRIPTDIR
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../dev/with-tools.sh
. "$SCRIPT_DIR/../dev/with-tools.sh"

req="${1:?usage: run-pinned.sh <requirements.txt> <command...>}"
shift
[ "$#" -gt 0 ] || {
  echo "no command given" >&2
  exit 2
}
grep -q -- '--hash=sha256:' "$req" || {
  echo "refusing: $req has no hashes" >&2
  exit 2
}

venv="$(mktemp -d)/venv"
uv venv --quiet "$venv"
if [ -x "$venv/bin/python" ]; then py="$venv/bin/python"; else py="$venv/Scripts/python.exe"; fi
uv pip install --quiet --python "$py" --require-hashes --no-deps -r "$req"
PATH="$venv/bin:$venv/Scripts:$PATH"
export PATH
exec "$@"
