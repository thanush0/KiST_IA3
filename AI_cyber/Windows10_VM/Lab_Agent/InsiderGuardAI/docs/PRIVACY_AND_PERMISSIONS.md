# Privacy and permissions

This agent is designed for authorized lab-owned endpoints with notice and governance approval. It collects aggregate system/network metrics, process counts and categories, optional allowlisted file-event counts, removable-volume mount/unmount counts, and best-effort authentication-event counts. It never reads file contents or captures keystrokes, screenshots, clipboard, credentials, browser content, packet payloads, or private communications.

Network byte deltas are host-wide, not attributable to an individual. Login event availability depends on OS audit configuration and permissions. USB detection is best-effort mounted-volume polling. File monitoring is opt-in and should be limited to specific research folders. Provide users with notice, retention limits, access controls, and an uninstall route. Protect `.env`, the SQLite database, and logs with OS file permissions and disk encryption.
