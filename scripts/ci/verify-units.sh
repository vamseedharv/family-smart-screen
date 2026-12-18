#!/usr/bin/env bash
# `systemd-analyze verify` for systemd/*.service and *.socket on an ubuntu CI runner.
# The units reference binaries that only exist on the device (/opt/family-companion/venv/..,
# /usr/bin/labwc, /usr/local/bin/ollama). On a THROWAWAY runner this script creates empty
# executable stubs at those paths so verify checks syntax, directive names and dependencies.
# It refuses to touch /opt and /usr/local unless you pass --yes (do not run it on a dev machine).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

[ "${1:-}" = "--yes" ] || {
  echo "refusing: this creates stub files under /opt and /usr. Re-run with --yes on a disposable machine." >&2
  exit 2
}
command -v systemd-analyze >/dev/null || {
  echo "systemd-analyze not found" >&2
  exit 2
}

# Every ExecStart binary in our units must exist for verify; derive the list instead of hard-coding it.
mapfile -t bins < <(grep -hE '^ExecStart=' systemd/*.service systemd/*.service.d/*.conf 2>/dev/null | sed -E 's/^ExecStart=[-@:+!]*//' | awk '{print $1}' | sort -u)
for b in "${bins[@]}"; do
  sudo install -D -m 0755 /dev/null "$b"
done
# kiosk.service's session command (-S ...) is a script path as well.
sudo install -D -m 0755 /dev/null /opt/family-companion/app/scripts/kiosk.sh

# The ollama base unit and drop-in belong together; verify the base unit with the drop-in dir beside it.
units=(systemd/backend.service systemd/voice.service systemd/kiosk.service systemd/fc-decode.socket systemd/fc-decode@.service systemd/ollama.service)
echo "verifying: ${units[*]}"
systemd-analyze verify --man=no "${units[@]}"
echo "systemd-analyze verify: OK (on-device 'systemd-analyze security' scores are still a manual check)"
