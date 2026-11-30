#!/usr/bin/env bash
set -euo pipefail
sudo systemctl disable --now insiderguard 2>/dev/null || true
sudo rm -f /etc/systemd/system/insiderguard.service
sudo systemctl daemon-reload
sudo rm -rf /opt/insiderguard_lab_agent /etc/insiderguard
echo "Data at /var/lib/insiderguard and logs at /var/log/insiderguard were retained. Remove manually only under your retention policy."
