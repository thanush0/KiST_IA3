#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
python "$ROOT/Installer/setup_local.py"
# Load each component's environment into its own process environment.
set -a
source "$ROOT/Central_Server/.env"
source "$ROOT/Administrator_Dashboard/insiderguard_admin/.env"
set +a
mkdir -p "$ROOT/.run"
cleanup() {
  [[ -n "${DASH_PID:-}" ]] && kill "$DASH_PID" 2>/dev/null || true
  [[ -n "${SERVER_PID:-}" ]] && kill "$SERVER_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM
(
  cd "$ROOT/Central_Server"
  exec python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
) &
SERVER_PID=$!
READY=0
for i in $(seq 1 40); do
  if python -c 'import urllib.request; urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=1)' >/dev/null 2>&1; then READY=1; break; fi
  sleep 0.5
done
if [[ "$READY" -ne 1 ]]; then echo "Central Server failed to start; inspect server configuration and logs." >&2; exit 1; fi
(
  cd "$ROOT/Administrator_Dashboard/insiderguard_admin"
  exec python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
) &
DASH_PID=$!
echo "Central Server: http://127.0.0.1:8000"
echo "Admin Dashboard: http://127.0.0.1:8501"
wait "$DASH_PID"
