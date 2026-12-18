#!/usr/bin/env bash
# Chromium kiosk launcher (US-008, ADR-019, SEC-26). Run as the compositor session command by
# kiosk.service (labwc -S), as the unprivileged user fc-kiosk.
#
# 1. Waits until GET /api/v1/health on 127.0.0.1:8000 returns HTTP 200. While waiting the screen
#    stays black (no browser, no error page). Logs ONE warning line per 60 s after the first 60 s
#    and keeps waiting: it never exits and never opens Chromium on an unreachable URL.
# 2. Starts Chromium in kiosk mode on http://127.0.0.1:8000/ (exec, so signals reach it).
#
# Everything else the browser may or may not do is decided by the managed policy
# /etc/chromium/policies/managed/fc.json (URL allow-list, no devtools, no downloads, ...).
#
# The forbidden-flag list is in ADR-019 (debugging port, sandbox/web-security off, insecure content,
# shared profile dir). CI greps this file and kiosk.service for every one of them, so they must not
# appear here, not even in comments.
#
# Test/dev knobs (all optional): FC_KIOSK_URL, FC_KIOSK_HEALTH_URL (must be http://127.0.0.1:<port>/...),
# FC_KIOSK_POLL_SECONDS (default 1), FC_KIOSK_WARN_SECONDS (default 60), FC_KIOSK_PROFILE_DIR.
# shellcheck source-path=SCRIPTDIR
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib/common.sh
. "$SCRIPT_DIR/lib/common.sh"
export FC_LOG_TAG=kiosk.sh

KIOSK_URL="${FC_KIOSK_URL:-http://127.0.0.1:8000/}"
HEALTH_URL="${FC_KIOSK_HEALTH_URL:-http://127.0.0.1:8000/api/v1/health}"
POLL_SECONDS="${FC_KIOSK_POLL_SECONDS:-1}"
WARN_SECONDS="${FC_KIOSK_WARN_SECONDS:-60}"
case "$WARN_SECONDS" in "" | *[!0-9]* | 0) fc_die "FC_KIOSK_WARN_SECONDS must be a positive integer" ;; esac

# The kiosk only ever shows the local backend (ADR-017/019): refuse anything else outright.
case "$KIOSK_URL" in
  http://127.0.0.1:[0-9]*/*) ;;
  *) fc_die "refusing KIOSK_URL '$KIOSK_URL': must be http://127.0.0.1:<port>/..." ;;
esac
case "$HEALTH_URL" in
  http://127.0.0.1:[0-9]*/*) ;;
  *) fc_die "refusing HEALTH_URL '$HEALTH_URL': must be http://127.0.0.1:<port>/..." ;;
esac

# Private profile under the kiosk user's own home, never a shared location (SEC-26).
PROFILE_DIR="${FC_KIOSK_PROFILE_DIR:-${HOME:-}/chromium-profile}"
case "$PROFILE_DIR" in
  /tmp/* | /var/tmp/* | /dev/shm/* | "" | /chromium-profile) fc_die "refusing shared or empty profile dir '$PROFILE_DIR'" ;;
esac

command -v curl >/dev/null 2>&1 || fc_die "curl is required"
CHROMIUM=""
for c in chromium-browser chromium; do
  if command -v "$c" >/dev/null 2>&1; then
    CHROMIUM="$c"
    break
  fi
done
[ -n "$CHROMIUM" ] || fc_die "Chromium not found (apt package chromium-browser)"

backend_healthy() {
  local code
  code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 2 "$HEALTH_URL" 2>/dev/null || true)"
  [ "$code" = "200" ]
}

fc_info "waiting for backend health at $HEALTH_URL"
start=$SECONDS
next_warn="$WARN_SECONDS"
until backend_healthy; do
  sleep "$POLL_SECONDS"
  if [ $((SECONDS - start)) -ge "$next_warn" ]; then
    fc_warn "WARNING: backend still not healthy after $((SECONDS - start))s; still waiting (will not open the browser on an unreachable URL)"
    next_warn=$((next_warn + WARN_SECONDS))
  fi
done
fc_info "backend healthy; starting Chromium"

mkdir -p "$PROFILE_DIR"
chmod 700 "$PROFILE_DIR" 2>/dev/null || true

exec "$CHROMIUM" \
  --kiosk \
  --noerrdialogs \
  --disable-pinch \
  --overscroll-history-navigation=0 \
  --autoplay-policy=no-user-gesture-required \
  --user-data-dir="$PROFILE_DIR" \
  --ozone-platform=wayland \
  --no-first-run \
  --no-default-browser-check \
  --hide-crash-restore-bubble \
  --disable-session-crashed-bubble \
  --disable-infobars \
  --disable-translate \
  --disable-background-networking \
  --disable-component-update \
  --disable-sync \
  --disable-breakpad \
  --disable-features=Translate,MediaRouter,OptimizationHints \
  --password-store=basic \
  "$KIOSK_URL"
