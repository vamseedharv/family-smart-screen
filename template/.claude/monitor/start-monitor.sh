#!/usr/bin/env bash
# Starts the Team Monitor dashboard for this project and opens it in your browser.
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PORT="${MONITOR_PORT:-4317}"
command -v node >/dev/null || { echo "Node.js is required: https://nodejs.org"; exit 1; }
( sleep 1; (command -v open >/dev/null && open "http://localhost:$PORT") || (command -v xdg-open >/dev/null && xdg-open "http://localhost:$PORT") || true ) &
exec node "$(dirname "$0")/server.js" "$ROOT"
