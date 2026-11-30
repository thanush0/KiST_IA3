#!/usr/bin/env bash
set -euo pipefail
sudo launchctl bootout system /Library/LaunchDaemons/com.insiderguard.labagent.plist 2>/dev/null || true
sudo rm -f /Library/LaunchDaemons/com.insiderguard.labagent.plist
sudo rm -rf /opt/insiderguard_lab_agent
echo "Auto-start and program files removed (including the local event queue under /opt/insiderguard_lab_agent/data). Logs in /var/log/insiderguard are retained."
