#!/usr/bin/env bash
# Runs every service of the stack as a child process of this script. Each log line is prefixed with the service
# name, a crashed service is started again after 5 seconds, and SIGTERM (docker stop) stops them all cleanly.
set -u

# Refuse to run with an empty or placeholder key (the value shipped in .env.example).
case "${RYUREX_API_KEYS:-}" in
  ""|change-me*|*:change-me*|*,change-me*)
    echo "[start] RYUREX_API_KEYS is empty or still the change-me placeholder. Set RYUREX_API_KEYS and ENGINE_INTERNAL_API_KEY in .env to the same long random value, then run: docker compose up -d" >&2
    exit 1;;
esac
case "${ENGINE_INTERNAL_API_KEY:-}" in
  change-me*)
    echo "[start] ENGINE_INTERNAL_API_KEY is still the change-me placeholder. Set it in .env to the same value as RYUREX_API_KEYS." >&2
    exit 1;;
esac

mkdir -p /data/data /data/config /data/cache /data/logs

supervise() {
  local name=$1 dir=$2
  shift 2
  local child=0 stop=0 rc=0
  trap 'stop=1; [ "$child" -gt 0 ] && kill -TERM "$child" 2>/dev/null' TERM INT
  while [ "$stop" = 0 ]; do
    cd "$dir" || exit 1
    "$@" > >(sed -u "s/^/[$name] /") 2>&1 &
    child=$!
    wait "$child"; rc=$?
    while kill -0 "$child" 2>/dev/null; do wait "$child"; rc=$?; done
    child=0
    [ "$stop" = 1 ] && break
    echo "[$name] exited with code $rc, restarting in 5 seconds"
    sleep 5 &
    wait $! || true
  done
  echo "[$name] stopped"
}

pids=()
start() { supervise "$@" & pids+=($!); }

trap 'echo "[start] stopping all services"; kill -TERM "${pids[@]}" 2>/dev/null' TERM INT

start engine /app/gui uvicorn app.backend.srv.headless_api_backend:app --host 0.0.0.0 --port 3420 --workers 2
start head /app uvicorn head.api.app:app --host 0.0.0.0 --port 3069
start web /app/web env PORT=3670 HOSTNAME=0.0.0.0 NODE_ENV=production node server.js
start collector /app/gui python app/tools/backend/srv/timeseries_1m_collector.py
start stat-cache /app/gui python tools/stat_engine_cache_warmer.py --loop
if [ "${RYUREX_PAPER_TRADER:-0}" = "1" ]; then
  # Server mode: no desktop login. The fleet writes to RYUREX_FLEET_DB, which the engine reads too.
  export RYUREX_FLEET_SERVER="${RYUREX_FLEET_SERVER:-1}"
  start paper-trader /app/gui python app/backend/local_paper_fleet.py
fi

echo "[start] services started: ${#pids[@]}"
while kill -0 "${pids[@]}" 2>/dev/null; do wait "${pids[@]}" 2>/dev/null || true; done
