#!/usr/bin/env bash
# Installs the agent as a hardened systemd service. Requires: sudo, systemd, python3-venv.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST=/opt/insiderguard_lab_agent
if [ ! -f "$ROOT/.env" ]; then
  echo "ERROR: $ROOT/.env not found. Run: cp .env.example .env  and set CENTRAL_SERVER_URL (and ENROLLMENT_CODE / USER_ID_SALT)." >&2; exit 1
fi
sudo useradd --system --home /var/lib/insiderguard --shell /usr/sbin/nologin insiderguard 2>/dev/null || true
sudo mkdir -p "$DEST" /etc/insiderguard /var/lib/insiderguard /var/log/insiderguard
# copy the code only: never copy the secret .env or a development .venv into the world-readable install dir
tar -C "$ROOT" --exclude=.env --exclude=.venv --exclude=data --exclude=logs --exclude=.pytest_cache --exclude=__pycache__ -cf - . | sudo tar -C "$DEST" -xf -
sudo python3 -m venv "$DEST/.venv"
sudo "$DEST/.venv/bin/pip" install -r "$DEST/requirements.txt"
sudo install -m 640 -o root -g insiderguard "$ROOT/.env" /etc/insiderguard/agent.env
# the unit sets ProtectSystem=strict: state and logs MUST live under the ReadWritePaths
grep -q '^QUEUE_DB_PATH=' /etc/insiderguard/agent.env || echo 'QUEUE_DB_PATH=/var/lib/insiderguard/events.sqlite3' | sudo tee -a /etc/insiderguard/agent.env >/dev/null
grep -q '^LOG_PATH=' /etc/insiderguard/agent.env || echo 'LOG_PATH=/var/log/insiderguard/agent.log' | sudo tee -a /etc/insiderguard/agent.env >/dev/null
sudo sed -i 's#^QUEUE_DB_PATH=\./data/.*#QUEUE_DB_PATH=/var/lib/insiderguard/events.sqlite3#; s#^LOG_PATH=\./logs/.*#LOG_PATH=/var/log/insiderguard/agent.log#' /etc/insiderguard/agent.env
sudo cp "$ROOT/service/insiderguard.service" /etc/systemd/system/
sudo chown -R insiderguard:insiderguard /var/lib/insiderguard /var/log/insiderguard
sudo systemctl daemon-reload
echo "Review /etc/insiderguard/agent.env, then run: sudo systemctl enable --now insiderguard"
