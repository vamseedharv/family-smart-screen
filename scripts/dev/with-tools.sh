#!/usr/bin/env bash
# Put uv and Node.js on PATH when they are installed but not on PATH (typical on Windows with
# winget + fnm in a bare Git Bash), then run a command.
#
#   bash scripts/dev/with-tools.sh uv run --frozen pytest -q
#   source scripts/dev/with-tools.sh        # just fixes PATH in the current shell
#
# Overrides: FC_UV_DIR, FC_NODE_DIR (a directory that contains uv / node).

fc__posix() {
  if command -v cygpath >/dev/null 2>&1; then
    cygpath -u "$1" 2>/dev/null || printf '%s' "$1"
  else
    printf '%s' "$1"
  fi
}

# Print the highest-versioned existing directory among the glob arguments.
fc__latest() {
  local d
  for d in "$@"; do if [ -d "$d" ]; then printf '%s\n' "$d"; fi; done | sort -V | tail -n 1
}

fc__has_exe() { [ -x "$1/$2" ] || [ -x "$1/$2.exe" ] || [ -x "$1/$2.cmd" ]; }

fc_tools_path() {
  local la="" ad="" home="${HOME:-}" d add=""
  [ -n "${LOCALAPPDATA:-}" ] && la="$(fc__posix "$LOCALAPPDATA")"
  [ -n "${APPDATA:-}" ] && ad="$(fc__posix "$APPDATA")"

  if ! command -v uv >/dev/null 2>&1; then
    for d in "${FC_UV_DIR:-}" "$home/.local/bin" "$home/.cargo/bin" /usr/local/bin \
      "$la/Microsoft/WinGet/Links" "$la"/Microsoft/WinGet/Packages/astral-sh.uv_*; do
      [ -n "$d" ] && fc__has_exe "$d" uv && {
        add="$d:$add"
        break
      }
    done
  fi

  if ! command -v node >/dev/null 2>&1; then
    d="${FC_NODE_DIR:-}"
    if [ -z "$d" ] || ! fc__has_exe "$d" node; then
      d="$(fc__latest "$ad"/fnm/node-versions/*/installation \
        "$home"/.local/share/fnm/node-versions/*/installation/bin \
        "$home"/.nvm/versions/node/*/bin \
        "$la"/fnm_multishells/*/ \
        "/c/Program Files/nodejs" "/usr/local/bin")"
      [ -n "$d" ] && ! fc__has_exe "$d" node && d=""
    fi
    [ -n "$d" ] && add="$d:$add"
  fi

  if [ -n "$add" ]; then
    PATH="${add}${PATH}"
    export PATH
  fi
  return 0
}

# Windows + Microsoft Store Python: the Store build is a packaged app whose view of %LOCALAPPDATA%
# is redirected, so uv's interpreter probe (it unpacks a helper into <uv cache>/.tmpXXXX and has
# Python import it) fails with "No module named 'python'" when the cache lives under AppData.
# Keeping the cache outside AppData avoids it. Harmless for other Python builds; respects an
# explicit UV_CACHE_DIR.
fc_uv_cache_workaround() {
  case "$(uname -s 2>/dev/null)" in
    MINGW* | MSYS* | CYGWIN*)
      if [ -z "${UV_CACHE_DIR:-}" ] && [ -n "${HOME:-}" ]; then
        UV_CACHE_DIR="$(fc__posix "$HOME")/.cache/uv"
        export UV_CACHE_DIR
      fi
      ;;
  esac
  return 0
}

fc_tools_path
fc_uv_cache_workaround

# Run mode (executed, not sourced).
if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  if [ "$#" -eq 0 ]; then
    echo "usage: $0 <command> [args...]" >&2
    exit 2
  fi
  exec "$@"
fi
