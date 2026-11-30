# Release Manifest

This unified release is assembled from the user-supplied repaired Lab Agent, Central Server, Administrator Dashboard, and integration ZIP packages, with the integration changes documented in `VALIDATION_REPORT.md`.

## Directories
- `Lab_Agent/InsiderGuardAI/` — endpoint agent, collectors, queue, communication client, installer scripts, tests.
- `Central_Server/` — FastAPI service, database models, rules engine, API docs, tests.
- `Administrator_Dashboard/insiderguard_admin/` — Streamlit dashboard, Central Server adapter, legacy standalone backend, tests.
- `Installer/` — local setup and launch helpers (not native signed installers).
- `Tests/` — API smoke test, full Streamlit AppTest E2E harness, and supplied historical E2E evidence.
- `Documentation/` — architecture, API summary, security, known limitations, and validation reports.

## Independently executed in this environment
- Central Server: 35/35 tests passed.
- Lab Agent: 37/37 tests passed.
- Administrator Dashboard: 47/47 tests passed.
- Real Lab Agent ↔ Central Server API smoke test: 9/9 checks passed.
- Python compilation and shell syntax checks passed.

The full Streamlit AppTest E2E harness and real browser workflow were not rerun in this environment. See `Documentation/VALIDATION_REPORT.md`.
