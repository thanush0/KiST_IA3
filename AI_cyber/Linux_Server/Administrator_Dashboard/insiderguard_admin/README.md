# InsiderGuard AI — Administrator Dashboard

Streamlit dashboard for the InsiderGuard AI Central Server. In this unified release, **Central Server mode is the default** and is the authoritative source of agent, activity, detection, alert, and audit data.

## Run locally

From the release root, install the unified development requirements, configure the Central Server and dashboard environment files, start the Central Server on `127.0.0.1:8000`, then start this dashboard on `127.0.0.1:8501`. See the release-root `README.md` for the complete workflow.

## Backend mode

- `IG_BACKEND_MODE=central` (default): calls the Central Server through `services/central_adapter.py`. Set `IG_API_URL` to the Central Server base URL.
- `IG_BACKEND_MODE=standalone`: legacy local demo backend only. It is not connected to Lab Agents and must not be treated as the production architecture.

In Central Server mode, capabilities absent from the Central Server (fine-grained RBAC, behaviour baselines, user/computer administration, editable server configuration, and model-evaluation metrics) are explicitly unavailable. The Central Server currently has a single ADMIN role. UI permission gating is not a substitute for server-side RBAC.

## Detection and privacy

The supplied Central Server uses a transparent rules baseline unless a separately trained, trusted, compatible model is configured. Rule scores are 0–100 rule points, not probabilities. Alerts are investigation indicators, not proof of intent. No automatic punitive action is taken.

The system is designed not to collect keystrokes, screenshots, clipboard contents, passwords, document contents, browser contents, or network packet payloads.

## Security note

Local HTTP is for development only. Production deployments must terminate HTTPS at a trusted reverse proxy, use strong secrets, restrict network access, use a supported production database, and implement server-side RBAC and administrator token revocation before operational deployment.
