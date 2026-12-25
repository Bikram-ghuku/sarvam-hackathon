#!/usr/bin/env bash
# Run Setu locally with one command.
#   ./run.sh           demo mode: free, no API key, canned sentences
#   ./run.sh --real    real Sarvam speech (needs SARVAM_API_KEY in .env; costs credits)
# SETU_API_PORT / SETU_WEB_PORT change the ports (default 8000 / 3000).
# Then open http://localhost:3000 in two browser windows (or one normal, one private).
set -euo pipefail
cd "$(dirname "$0")"

API_PORT=${SETU_API_PORT:-8000}
WEB_PORT=${SETU_WEB_PORT:-3000}
export NEXT_PUBLIC_SETU_API="http://localhost:$API_PORT"
REAL=0
[[ "${1:-}" == "--real" ]] && REAL=1

need() { command -v "$1" >/dev/null || { echo "Setu needs $1: $2"; exit 1; }; }
need uv   "https://docs.astral.sh/uv/getting-started/installation/"
need node "https://nodejs.org (version 20 or newer)"
need npm  "it comes with Node.js"

if [[ $REAL == 1 ]]; then
  grep -q '^SARVAM_API_KEY=.\+' .env 2>/dev/null || { echo "Put SARVAM_API_KEY=... in .env first (see .env.example)"; exit 1; }
  export SETU_MOCK=0
  echo "Real mode: every call spends Sarvam credits (logged in runs/ledger.jsonl)"
else
  export SETU_MOCK=1
  echo "Demo mode: free, captions are canned sample sentences. Use ./run.sh --real for live speech"
fi

for port in "$API_PORT" "$WEB_PORT"; do
  if (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null || (exec 3<>"/dev/tcp/::1/$port") 2>/dev/null; then
    echo "Port $port is already in use. Stop what runs there, or set SETU_API_PORT / SETU_WEB_PORT"; exit 1
  fi
done
echo "Installing dependencies (first run only takes a minute)..."
uv sync --quiet
[[ -d web/node_modules ]] || (cd web && npm install --silent)

pids=()
# Ctrl+C or any exit stops everything this script started, children included (uv run's uvicorn,
# npx's next-server): they all share this script's process group.
trap 'trap - EXIT INT TERM; kill 0 2>/dev/null || true' EXIT INT TERM

uv run uvicorn setu.app:app --host 127.0.0.1 --port "$API_PORT" --log-level warning &
pids+=($!)
(cd web && exec npx next dev --hostname localhost --port "$WEB_PORT") &
pids+=($!)

up=0
for _ in $(seq 1 90); do
  if curl -s "http://localhost:$API_PORT/health" >/dev/null && curl -s -o /dev/null "http://localhost:$WEB_PORT"; then up=1; break; fi
  for p in "${pids[@]}"; do kill -0 "$p" 2>/dev/null || { echo "Setu failed to start (see the messages above)"; exit 1; }; done
  sleep 1
done
[[ $up == 1 ]] || { echo "Setu did not come up in 90 s (see the messages above)"; exit 1; }
echo
echo "Setu is running: http://localhost:$WEB_PORT"
echo "Start a call there, open the invite link in a second window, and talk (or use Test clip)."
echo "Ctrl+C stops everything."
wait
