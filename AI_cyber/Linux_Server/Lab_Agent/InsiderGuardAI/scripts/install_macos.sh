#!/usr/bin/env bash
# Installs the agent as a launchd daemon (runs as root by default; see docs/SERVICE_INSTALL.md). NOT validated on real macOS hardware.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST=/opt/insiderguard_lab_agent
[ -f "$ROOT/.env" ] || { echo "ERROR: $ROOT/.env not found. Run: cp .env.example .env and configure it." >&2; exit 1; }
sudo mkdir -p "$DEST" /var/log/insiderguard
tar -C "$ROOT" --exclude=.env --exclude=.venv --exclude=data --exclude=logs --exclude=.pytest_cache --exclude=__pycache__ -cf - . | sudo tar -C "$DEST" -xf -
sudo mkdir -p "$DEST/data" "$DEST/logs"
sudo python3 -m venv "$DEST/.venv"
sudo "$DEST/.venv/bin/pip" install -r "$DEST/requirements.txt"
sudo install -m 600 -o root -g wheel "$ROOT/.env" "$DEST/.env"      # read from WorkingDirectory by python-dotenv
grep -q '^QUEUE_DB_PATH=' "$DEST/.env" && sudo sed -i '' "s#^QUEUE_DB_PATH=.*#QUEUE_DB_PATH=$DEST/data/events.sqlite3#" "$DEST/.env" || echo "QUEUE_DB_PATH=$DEST/data/events.sqlite3" | sudo tee -a "$DEST/.env" >/dev/null
grep -q '^LOG_PATH=' "$DEST/.env" && sudo sed -i '' "s#^LOG_PATH=.*#LOG_PATH=$DEST/logs/agent.log#" "$DEST/.env" || echo "LOG_PATH=$DEST/logs/agent.log" | sudo tee -a "$DEST/.env" >/dev/null
sudo cp "$ROOT/service/com.insiderguard.labagent.plist" /Library/LaunchDaemons/
sudo chown root:wheel /Library/LaunchDaemons/com.insiderguard.labagent.plist; sudo chmod 644 /Library/LaunchDaemons/com.insiderguard.labagent.plist
echo "Review $DEST/.env, then: sudo launchctl bootstrap system /Library/LaunchDaemons/com.insiderguard.labagent.plist"
