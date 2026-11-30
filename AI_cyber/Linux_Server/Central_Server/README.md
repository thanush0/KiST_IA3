# InsiderGuard AI — Central Server

A defensive, investigation-support backend for authorized research-lab computers. It receives only permitted activity metadata from the existing cross-platform agent. It does not collect document contents, keystrokes, passwords, clipboard contents or personal communications, and it never automatically disables accounts or devices.

## Inspection report

The existing project provided the cross-platform agent, agent event schema, SQLite offline queue, HTTPS client and installer. No existing Central Server, trained model, preprocessing pipeline, dashboard backend, database schema or model artifact was present in the supplied project files. This server therefore preserves the existing agent API contract and provides a documented optional model adapter. A rule baseline is clearly identified as such and is not described as ML.

## Quick start (development)

Python 3.10+ is required.

```bash
python -m venv .venv
# Linux/macOS
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and set a unique `SECRET_KEY` and a strong `ADMIN_BOOTSTRAP_PASSWORD` before first start. Then:

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The database is created automatically on first startup for this initial release. Check `GET /health`; OpenAPI docs are at `/docs`. The bootstrap admin is created only if the credentials are changed from the unsafe example defaults.

## Agent compatibility

The endpoints match the existing agent's client:
- `POST /api/v1/agents/register` with `{hostname, operating_system, agent_version}` returns `{agent_id, token}`.
- `POST /api/v1/agents/heartbeat` accepts the registered agent's bearer token.
- `POST /api/v1/activity/batch` accepts `{events:[...]}` and returns `accepted_event_ids`.

The existing agent persists the returned `agent_id` and token in its local `data/agent_credentials.json` file. The server accepts the event names currently emitted by that agent: `LOGIN_ACTIVITY`, `FILE_ACTIVITY`, `USB_ACTIVITY`, `NETWORK_ACTIVITY`, `SYSTEM_HEALTH` and `SYSTEM_ACTIVITY`, as well as the more granular event types listed in the project specification.

## Security / production

Set `AGENT_ENROLLMENT_SECRET` to require the `X-Enrollment-Code` header at registration; deliver that code through an out-of-band provisioning process. The current agent package needs a small client/config update to send this header before enabling that setting. Admins can rotate a registered agent credential with `POST /api/v1/agents/{agent_id}/rotate-token`; the new token is returned once. Use HTTPS termination at a private-network reverse proxy, firewall the service to the lab VLAN, rotate secrets, back up the database, configure allowed dashboard origins, and use PostgreSQL for multi-server deployments. Do not expose this service directly to the public internet. A lightweight per-process request limiter is included for login, registration and general API traffic; it is not distributed across workers, so enforce rate limits at the reverse proxy in production.

## Model integration

Set `MODEL_PATH` to a trusted Joblib artifact and `MODEL_METADATA_PATH` to JSON containing `feature_names` in exact training order, plus optional `model_name` and `model_version`. The artifact must include the training-fitted preprocessing pipeline. Never load untrusted Joblib files. If no compatible model is configured, the server uses a transparent, deterministic rules baseline and reports `ml_model_available: false`. Rule scores are contextual risk scores, not probabilities. Replace/validate rules against the institution's approved policy before operational use.

## API coverage

Agent registration, heartbeat, revocation, single/batch event ingestion, event browsing, prediction browsing, alerts and investigation notes, dashboard overview/trends, computers, users, model status, reports and audit log endpoints are implemented. Administrator endpoints require a bearer token from `/api/v1/auth/login`.

## Tests

Run `pytest -q`. `tests/conftest.py` forces a throw-away SQLite file in a temp directory and refuses to run against any other database (the original fixture dropped all tables of the default `./data/insiderguard.db`). Set `SECRET_KEY` (>=32 chars) before starting the server; it refuses placeholders.
