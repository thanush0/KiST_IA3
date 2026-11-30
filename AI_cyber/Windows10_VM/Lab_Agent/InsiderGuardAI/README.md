# InsiderGuard AI — Laboratory Agent

A transparent, consent-based endpoint metadata agent for **Windows 10/11, Linux (Ubuntu/Kali and other systemd distributions), and macOS**. It collects limited operational metadata, buffers events in SQLite, and sends acknowledged batches to a configured InsiderGuard Central Server.

## Important integration note
The Central Server implementation/API contract was not supplied with this project. The client uses configurable endpoints:
- `POST /api/v1/agents/register`
- `POST /api/v1/agents/heartbeat`
- `POST /api/v1/activity/batch`

The client is verified against the InsiderGuard Central Server contract (see `docs/API_CONTRACT.md`): enrollment, heartbeat and batch upload with `acknowledged_event_ids`. No mock server is shipped; `integration/e2e_full.py` in the validation bundle runs the real server.

## Privacy and deployment
- Install only on lab computers with institutional authorization and appropriate user notice.
- File monitoring is **off by default**. If enabled, configure only approved directories.
- File contents, keystrokes, screenshots, clipboard, packet payloads, browser data, and credentials are never collected.
- User identifiers are pseudonymized with SHA-256 and a salt from `USER_ID_SALT` (the installer generates one; use the SAME secret value on every lab computer if pseudonyms must match across computers). Without it a public default salt is used and a warning is logged. When the agent runs as a service account (root, SYSTEM, `insiderguard`) it attributes activity to the interactively logged-in user only if exactly one is logged in; otherwise `user_id` is null.
- The agent is visible, logged, and removable. Do not conceal it or bypass endpoint security.
- Run as a dedicated least-privilege service account. Elevated privileges may be required only for selected OS audit sources.

## Install
Python 3.10+ recommended.

### Windows PowerShell
```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env and set CENTRAL_SERVER_URL and enrollment credentials
python main.py
```
Optional Windows service: install `pywin32`, then follow `docs/SERVICE_INSTALL.md`. Service wrapper is intentionally not installed automatically.

### Linux / macOS
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env and set CENTRAL_SERVER_URL and enrollment credentials
python main.py
```
For Linux systemd and macOS launchd examples, see `docs/SERVICE_INSTALL.md`. Keep the service visible and run as a dedicated account.

## Enrollment
Set `CENTRAL_SERVER_URL`. On first run, if `AGENT_ID` is empty, the agent calls `/api/v1/agents/register` with hostname, OS, and agent version. The server must return `{"agent_id":"...","token":"..."}`. Store the token in a protected environment/config secret store; do not commit `.env`.

## Configuration
See `.env.example`. `FILE_MONITOR_ENABLED=false` by default. `FILE_MONITOR_PATHS` is a comma-separated allowlist; `FILE_MONITOR_EXCLUDE` is a comma-separated exclusion list. Do not configure broad home directories or personal folders.

## Run and verify
```bash
python main.py
pytest -q
python main.py --once
```
`--once` collects one snapshot and attempts one upload cycle, then exits.

## Architecture
`collectors/` contains OS metadata collectors; `events/` validates and aggregates; `storage/` persists pending events; `communication/` handles enrollment, heartbeat and HTTPS upload; `service/` contains service templates.

## Limitations
- **Login monitoring is implemented for Linux auth logs only** (Ubuntu `/var/log/auth.log`; Kali/journald-only systems need a readable log file). On Windows and macOS the agent reports `supported_source_count: 0` and zero counts - that is *not* evidence of no logins. The service user needs read access to the auth log (e.g. membership of `adm`), which is a deliberate local privilege decision. Login auditing is OS-policy dependent. This baseline reads a small set of conventional system logs when readable; it does not change audit policy. Windows Security log access and macOS unified-log access may require administrator-approved configuration and are not enabled by default.
- USB detection is based on mounted-volume metadata polling; it does not inspect device contents.
- Network transfer values are host-wide interface counter deltas, not per-user attribution.
- Process monitoring emits counts and coarse metadata only; process command lines and environment variables are excluded.
- Test suite uses mocked inputs and does not prove live integration with your institution's server or every OS release.
\nEnrollment credentials returned by the server are stored in `data/agent_credentials.json` with restrictive file permissions so the agent does not enroll again after every restart. Protect the data directory and include it in backup/retention policy.\n