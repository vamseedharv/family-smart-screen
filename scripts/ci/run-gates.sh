#!/usr/bin/env bash
# Run every command in .claude/quality-gates.txt, in order, failing fast. CI and local runs use the
# exact same list (ADR-015). Lines starting with # and blank lines are ignored.
#
#   bash scripts/ci/run-gates.sh [path/to/gates.txt]
#
# Locally in a bare Git Bash (uv/Node not on PATH) this script finds them via with-tools.sh.
# shellcheck source-path=SCRIPTDIR
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
# shellcheck source=../dev/with-tools.sh
. "$ROOT/scripts/dev/with-tools.sh"
cd "$ROOT"

GATES="${1:-.claude/quality-gates.txt}"
[ -f "$GATES" ] || {
  echo "gates file not found: $GATES" >&2
  exit 2
}

count=0
while IFS= read -r line || [ -n "$line" ]; do
  line="${line%$'\r'}"
  # Trim leading/trailing whitespace.
  line="${line#"${line%%[![:space:]]*}"}"
  line="${line%"${line##*[![:space:]]}"}"
  case "$line" in '' | '#'*) continue ;; esac
  count=$((count + 1))
  echo "::group::gate $count: $line"
  echo "+ $line"
  if ! bash -c "$line"; then
    echo "::endgroup::"
    echo "GATE FAILED: $line" >&2
    exit 1
  fi
  echo "::endgroup::"
done <"$GATES"

if [ "$count" -eq 0 ]; then
  echo "no gates defined in $GATES (refusing to pass an empty gate list)" >&2
  exit 3
fi
echo "all $count gates passed"
