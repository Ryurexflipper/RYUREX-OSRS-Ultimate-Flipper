#!/usr/bin/env bash
# Runs the services as child processes of this script. Each log line starts with the service name, a crashed service
# is started again after 5 seconds, and SIGTERM (docker stop) stops them all.
set -u

if [ -z "${RYUREX_API_KEYS:-}" ] || [ "${RYUREX_API_KEYS:-}" != "${ENGINE_INTERNAL_API_KEY:-}" ]; then
  echo "[start] config/docker.env is missing the service key. Start the container from the app once." >&2
  exit 1
fi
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

start engine /app/gui uvicorn app.backend.srv.headless_api_backend:app --host 0.0.0.0 --port 3420 --no-access-log --timeout-graceful-shutdown 5
start head /app uvicorn head.api.app:app --host 0.0.0.0 --port 3069 --no-access-log --timeout-graceful-shutdown 5
start web /app/web env PORT=3670 HOSTNAME=0.0.0.0 NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 node server.js
start collector /app/gui python app/tools/backend/srv/timeseries_1m_collector.py

echo "[start] services started: ${#pids[@]}"
while kill -0 "${pids[@]}" 2>/dev/null; do wait "${pids[@]}" 2>/dev/null || true; done
