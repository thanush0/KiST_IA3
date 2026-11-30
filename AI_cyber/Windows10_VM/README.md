# InsiderGuard AI — Unified Prototype Release

**Architecture:** Lab Agent → Central Server → Database → Administrator Dashboard.

This package combines the repaired Lab Agent, Central Server, Administrator Dashboard, and integration harness. The dashboard now defaults to Central Server mode. Development defaults use localhost HTTP; this is **not** a production deployment configuration.

## Components

- `Lab_Agent/InsiderGuardAI`: visible, uninstallable endpoint agent for authorized lab computers.
- `Central_Server`: FastAPI API, database, agent enrollment/authentication, event ingestion, rule-based detections, alerts, audit and reports.
- `Administrator_Dashboard/insiderguard_admin`: Streamlit dashboard connected to the Central Server by default.
- `Installer`: setup and local development launch helpers.
- `Tests`: cross-component synthetic-data test harness.
- `Documentation`: architecture, API, security, known limitations and validation notes.

## Requirements

Python 3.10+ (Python 3.13 was used for this container's server test). Install dependencies from the release root:

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
```

## Configure local development

1. Copy `Central_Server/.env.example` to `Central_Server/.env`.
2. Generate a random `SECRET_KEY` (at least 32 characters), a strong `ADMIN_BOOTSTRAP_PASSWORD`, and an `AGENT_ENROLLMENT_SECRET` (at least 16 characters). Set all three in the server `.env`.
3. Copy `Administrator_Dashboard/insiderguard_admin/.env.example` to `.env` in that directory. Set `IG_BACKEND_MODE=central`, `IG_API_URL=http://127.0.0.1:8000`, and a strong `IG_SECRET_KEY`.
4. Copy `Lab_Agent/InsiderGuardAI/.env.example` to `.env` in the agent directory. Set `CENTRAL_SERVER_URL=http://127.0.0.1:8000`, `ENROLLMENT_CODE` to the same value as the server's `AGENT_ENROLLMENT_SECRET`, and a unique `USER_ID_SALT`.
5. Keep local HTTP bound to localhost. For production, use HTTPS with a trusted certificate and `TLS_VERIFY=true`.

## Start the Central Server

```bash
cd Central_Server
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Check `http://127.0.0.1:8000/health`. API docs are at `/docs`.

## Start the Administrator Dashboard

In a second terminal:

```bash
cd Administrator_Dashboard/insiderguard_admin
# Ensure IG_BACKEND_MODE=central and IG_API_URL=http://127.0.0.1:8000 are in the environment
python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
```

Sign in with the Central Server bootstrap username/password (default username `admin`; password is the value you configured).

## Enroll and run a Lab Agent

On an authorized test computer, install the Lab Agent dependencies and configure its `.env` as described above:

```bash
cd Lab_Agent/InsiderGuardAI
python -m pip install -r requirements.txt
python main.py --once
```

For continuous foreground operation, run `python main.py`. Use the platform installer scripts only after reviewing their effects and local policy. The agent is visible and must be installed only on authorized lab-owned devices.

## Tests

Central Server tests (run from `Central_Server`):

```bash
python -m pytest -q
```

Lab Agent tests (uses a standard-library polling fallback if optional watchdog is unavailable):

```bash
cd Lab_Agent/InsiderGuardAI && python -m pytest -q
```

Administrator tests (requires Streamlit and dashboard dependencies):

```bash
cd Administrator_Dashboard/insiderguard_admin && python -m pytest -q
```

API-level integration smoke test (runs the real Lab Agent against the real Central Server; no Streamlit/browser required):

```bash
python Tests/e2e_api_smoke.py
```

Full dashboard E2E test (from release root, with Streamlit installed):

```bash
python Tests/e2e_full.py
```

The E2E dashboard checks use Streamlit AppTest, not a real browser. The harness uses synthetic data and temporary databases. It does not validate real Windows/macOS service installation or physical USB devices.

## Current readiness

This is an **integrated prototype**, not production-ready. See `Documentation/KNOWN_LIMITATIONS.md` and `Documentation/VALIDATION_REPORT.md`. In particular, server-side fine-grained RBAC, admin-token revocation, enforced TLS deployment, cross-platform runtime validation, load testing, penetration testing, and a validated ML dataset/model remain outstanding. Rules scores are not probabilities.
