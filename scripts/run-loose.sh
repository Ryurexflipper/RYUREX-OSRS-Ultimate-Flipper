#!/usr/bin/env bash
# Run the stack without Docker. Needs Python 3.12 and Node 22.
#   ./scripts/run-loose.sh setup                 # once: venv, Python packages, npm ci, website build
#   ./scripts/run-loose.sh all                   # engine :3420, head :3069, web :3670, collector, stat-cache
#   ./scripts/run-loose.sh engine | head | web | collector | stat-cache | paper | gui
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
[ -f .env ] && set -a && . ./.env && set +a
if [ -x "$ROOT/.venv/bin/python" ]; then PY="$ROOT/.venv/bin/python"; else PY="${PYTHON:-python3}"; fi
export NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:3420 NEXT_PUBLIC_HEAD_AUTH_BASE_URL=http://127.0.0.1:3069
export NEXT_PUBLIC_SITE_URL="${NEXT_PUBLIC_SITE_URL:-http://127.0.0.1:3670}" ENGINE_INTERNAL_URL=http://127.0.0.1:3420
export RYUREX_FLEET_DB="${RYUREX_FLEET_DB:-$ROOT/gui/data/local_paper_fleet.db}"  # used by the engine and the paper trader
case "${1:-all}" in
  setup)
    "${PYTHON:-python3}" -m venv .venv
    .venv/bin/pip install -r gui/requirements.txt -r head/requirements.txt
    (cd web && npm ci && npm run build);;
  engine)     cd gui && "$PY" -m uvicorn app.backend.srv.headless_api_backend:app --host 127.0.0.1 --port 3420;;
  head)       PYTHONPATH="$ROOT" "$PY" -m uvicorn head.api.app:app --host 127.0.0.1 --port 3069;;
  web)        cd web && npx next start -p 3670 -H 127.0.0.1;;
  collector)  cd gui && "$PY" app/tools/backend/srv/timeseries_1m_collector.py;;
  stat-cache) cd gui && "$PY" tools/stat_engine_cache_warmer.py --loop;;
  paper)      export RYUREX_FLEET_SERVER="${RYUREX_FLEET_SERVER:-1}"
              mkdir -p gui/data; cd gui && "$PY" app/backend/local_paper_fleet.py;;
  gui)        cd gui && "$PY" app/frontend/flipper.py;;
  all)        trap 'trap "" INT TERM; kill 0; wait' INT TERM
              "$0" engine & "$0" head & "$0" collector & "$0" stat-cache & "$0" web & wait;;
  *) echo "usage: $0 setup|all|engine|head|web|collector|stat-cache|paper|gui"; exit 1;;
esac
