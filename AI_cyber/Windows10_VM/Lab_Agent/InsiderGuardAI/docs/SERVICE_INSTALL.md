# Background service deployment

## Linux (systemd)
1. Configure `.env` before installation.
2. Run `sudo bash scripts/install_linux.sh`.
3. Review `/etc/insiderguard/agent.env` permissions and values.
4. Run `sudo systemctl enable --now insiderguard`.
5. Check `sudo systemctl status insiderguard` and `journalctl -u insiderguard -f`.
6. Remove with `sudo bash scripts/uninstall_linux.sh`.

The service template uses a dedicated `insiderguard` account and hardening options. If a selected audit log requires extra access, grant narrowly scoped read permission rather than running the whole agent as root.

## macOS (launchd)
Run `bash scripts/install_macos.sh` after configuring `.env`. Review the plist and secret provisioning, then load it with `sudo launchctl load /Library/LaunchDaemons/com.example.insiderguard.agent.plist`. Check with `sudo launchctl list | grep insiderguard`. Unload before uninstalling. A production deployment should use a managed package and protected secret provisioning.

## Windows
The included PowerShell script installs files and a virtual environment but does not silently register a privileged service. For a Windows service, use an institution-approved service wrapper or implement a signed pywin32 service host after deciding the service identity and audit-log permissions. Run visibly, document it, and provide administrators a stop/uninstall procedure.
