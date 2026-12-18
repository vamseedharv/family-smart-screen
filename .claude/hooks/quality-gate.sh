#!/usr/bin/env bash
# TaskCompleted hook: runs every command listed in .claude/quality-gates.txt.
# If any command fails, exit 2 blocks the task from being marked complete and
# the failure output is sent back to the agent so it can fix the problem.
# Escape hatch for emergencies only: set QUALITY_GATE_SKIP=1 in the environment.

set -u
cat >/dev/null 2>&1   # drain hook JSON from stdin (not needed)

[ "${QUALITY_GATE_SKIP:-0}" = "1" ] && exit 0

ROOT="${CLAUDE_PROJECT_DIR:-$(pwd)}"
GATES="$ROOT/.claude/quality-gates.txt"
[ -f "$GATES" ] || exit 0
cd "$ROOT" || exit 0

fail=0
report=""
ran=0
while IFS= read -r line || [ -n "$line" ]; do
  line="${line%$'\r'}"                       # tolerate CRLF files on Windows
  trimmed="$(printf '%s' "$line" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')"
  case "$trimmed" in ''|'#'*) continue ;; esac
  ran=$((ran + 1))
  out="$(bash -c "$trimmed" </dev/null 2>&1)"
  rc=$?
  if [ $rc -ne 0 ]; then
    fail=1
    report="${report}
--- FAILED (exit ${rc}): ${trimmed}
$(printf '%s\n' "$out" | tail -n 40)
"
  fi
done < "$GATES"

if [ $fail -ne 0 ]; then
  {
    echo "QUALITY GATE FAILED - the task cannot be marked complete yet."
    echo "Fix the failures below (or message the owner if they are outside your files), then complete the task again."
    printf '%s\n' "$report"
  } >&2
  exit 2
fi
exit 0
