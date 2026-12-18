#!/usr/bin/env bash
# PreToolUse hook (Bash): blocks destructive or unsafe shell commands for every agent.
# Exit 2 = block the command; the message on stderr is shown to the agent.
# No jq dependency, so it works in a plain Git Bash on Windows.

input="$(cat)"

block() {
  echo "BLOCKED by team guardrail: $1. If this is truly required, stop and ask the human lead." >&2
  exit 2
}

check() { printf '%s' "$input" | grep -Eiq -- "$1"; }

# Recursive force delete of root, home, cwd or everything
check 'rm[[:space:]]+-[a-z]*r[a-z]*[[:space:]]+(-[a-z]+[[:space:]]+)*(/|~|\*|\.)([[:space:]]|"|$)' && block "recursive delete of a root/home/working directory"
check 'Remove-Item[^"]*-Recurse[^"]*(C:\\\\|\$HOME|~)' && block "recursive delete of a system/home directory"
# Git history rewriting / pushing
check 'git[[:space:]]+push[^"]*(--force|[[:space:]]-f([[:space:]]|"|$))' && block "force push"
check 'git[[:space:]]+push[^"]*[[:space:]](origin[[:space:]]+)?(main|master)([[:space:]]|"|$)' && block "direct push to main/master"
check 'git[[:space:]]+reset[[:space:]]+--hard' && block "git reset --hard"
check 'git[[:space:]]+clean[[:space:]]+-[a-z]*f' && block "git clean -f"
check 'git[[:space:]]+branch[[:space:]]+-D' && block "force branch deletion"
check '--no-verify' && block "skipping git hooks (--no-verify)"
# Databases
check 'drop[[:space:]]+(database|schema)' && block "DROP DATABASE/SCHEMA"
check 'truncate[[:space:]]+table' && block "TRUNCATE TABLE"
# Disk / system
check '(^|[[:space:]"])mkfs' && block "filesystem format"
check 'format[[:space:]]+[a-z]:' && block "disk format"
check 'chmod[[:space:]]+-R[[:space:]]+777' && block "chmod -R 777"
# Piping remote scripts into a shell
check '(curl|wget|iwr|irm|Invoke-WebRequest|Invoke-RestMethod)[^"|]*\|[[:space:]]*(ba|z)?sh' && block "piping a remote script into a shell"
check '(iwr|irm|Invoke-WebRequest|Invoke-RestMethod)[^"|]*\|[[:space:]]*iex' && block "piping a remote script into Invoke-Expression"
# Deploys / publishing need human approval
check '(npm[[:space:]]+publish|docker[[:space:]]+push|kubectl[[:space:]]+(apply|delete)|terraform[[:space:]]+(apply|destroy)|az[[:space:]]+deployment|helm[[:space:]]+(install|upgrade|uninstall))' && block "publish/deploy command (needs human approval)"

exit 0
