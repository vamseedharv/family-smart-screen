# shellcheck shell=bash
# Shared helpers for Family Companion scripts. Source this file; do not execute it.

fc_ts() { date -u +%Y-%m-%dT%H:%M:%SZ; }

# Log with a syslog priority prefix when running under systemd (journald parses "<N>").
fc_log() {
  local level="$1"
  shift
  local prio=6
  case "$level" in
    ERROR) prio=3 ;;
    WARNING) prio=4 ;;
    INFO) prio=6 ;;
  esac
  if [ -n "${INVOCATION_ID:-}" ]; then
    printf '<%s>%s: %s\n' "$prio" "${FC_LOG_TAG:-fc}" "$*" >&2
  else
    printf '[%s] %s\n' "$level" "$*" >&2
  fi
}
fc_info() { fc_log INFO "$@"; }
fc_warn() { fc_log WARNING "$@"; }
fc_err() { fc_log ERROR "$@"; }
fc_die() {
  fc_err "$@"
  exit 1
}

# Absolute path of the repository root (the directory that contains scripts/).
fc_repo_root() {
  local here
  here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
  printf '%s' "$here"
}

# 44-character url-safe base64 string = a valid Fernet key (32 random bytes).
fc_gen_fernet_key() {
  head -c 32 /dev/urandom | base64 | tr -d '\n' | tr '+/' '-_'
}

# 64 url-safe characters from 48 random bytes = 384 bits (>= 256 bits required by ADR-018).
fc_gen_token() {
  head -c 48 /dev/urandom | base64 | tr -d '\n=' | tr '+/' '-_'
}

# True when a secret value is empty or is an unfilled template placeholder. EXACT forms only
# (prefix `CHANGE_ME` / `changeme`, or `<...>`): substring matching could discard a valid random
# key that happens to contain a word like "todo" (SEC-109). Pure bash, no forks.
fc_is_placeholder() {
  local v="${1:-}" rc=1
  [ -z "$v" ] && return 0
  shopt -s nocasematch
  case "$v" in
    change_me* | changeme* | "<"*) rc=0 ;;
  esac
  shopt -u nocasematch
  return "$rc"
}

# Read KEY from a KEY=VALUE file into the global FC_VAL (last occurrence wins). No subshell.
fc_env_read() {
  local file="$1" key="$2" line
  FC_VAL=""
  [ -f "$file" ] || return 0
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in "${key}="*) FC_VAL="${line#*=}" ;; esac
  done <"$file"
  return 0
}

# Print the value of KEY from a KEY=VALUE file (last occurrence wins; no quotes handling needed).
fc_env_get() {
  local file="$1" key="$2"
  [ -f "$file" ] || return 0
  fc_env_read "$file" "$key"
  printf '%s\n' "$FC_VAL"
}

# Replace KEY=... in FILE in place (keeps line order) or append it. Values must not contain
# newlines. Uses a temp file next to FILE with the caller's umask: call it under `umask 077`
# for secret files.
fc_env_set() {
  local file="$1" key="$2" value="$3" tmp line found=0
  tmp="${file}.tmp.$$"
  : >"$tmp"
  if [ -f "$file" ]; then
    while IFS= read -r line || [ -n "$line" ]; do
      case "$line" in
        "${key}="*)
          if [ "$found" -eq 0 ]; then
            printf '%s=%s\n' "$key" "$value" >>"$tmp"
            found=1
          fi
          ;;
        *) printf '%s\n' "$line" >>"$tmp" ;;
      esac
    done <"$file"
  fi
  [ "$found" -eq 1 ] || printf '%s=%s\n' "$key" "$value" >>"$tmp"
  mv "$tmp" "$file"
}
