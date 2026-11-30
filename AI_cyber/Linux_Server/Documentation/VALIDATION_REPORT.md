# InsiderGuard AI — Implementation Validation Report

## Scope
This report records the integration changes made in the unified release directory from the four user-supplied packages. Original ZIP files were not modified.

## Changes made
- Created a unified release layout containing Lab Agent, Central Server, Administrator Dashboard, Installer, Documentation, and Tests.
- Changed Administrator Dashboard default backend mode from `standalone` to `central`.
- Aligned dashboard development API URL to `http://127.0.0.1:8000`.
- Changed Lab Agent development default URL from `https://127.0.0.1:8443` to `http://127.0.0.1:8000`; production must use HTTPS.
- Added a standard-library polling fallback for optional file monitoring so the agent can run without watchdog in restricted/offline environments.
- Aligned Central Server default CORS origin to Streamlit's `http://127.0.0.1:8501`.
- Pinned component production dependencies and separated pytest into development requirements.
- Updated the E2E harness to use the unified directory layout and the active Python interpreter rather than hard-coded `../venvs` paths.
- Added architecture, API summary, security, and known-limitations documentation.

## Tests executed in this environment
- Central Server: `python -m pytest -q` — **35 passed**.
- Central Server Python compilation: passed.
- Lab Agent: `python -m pytest -q` — **37 passed** after adding a standard-library polling fallback when optional watchdog is absent.
- Administrator Dashboard: `python -m pytest -q` — **47 passed**.
- API integration smoke: `python Tests/e2e_api_smoke.py` — **9/9 passed** using the real Lab Agent and Central Server with synthetic/local test data.
- Full dashboard E2E: not rerun because Streamlit is not installed and the environment has no network access to install it; the existing full harness uses Streamlit AppTest.

## Prior validation evidence
The supplied `INSIDERGUARD_AI_COMPLETE_VALIDATION_REPORT.md` reports a 28-step E2E run in Claude's environment. The supplied historical results file is preserved as `Tests/e2e_results_supplied_2026-11-16.json`; it is not a run performed in this environment.

## Readiness
**Integrated prototype — not production-ready.** See `KNOWN_LIMITATIONS.md`.


## Independent review of uploaded Unified Release v0.1.0 (25 Nov 2026)

The uploaded archive was reviewed and two correctness fixes were applied; see `RELEASE_REVIEW_AND_FIXES.md`.

Post-fix component tests:
- Central Server: **37 passed**.
- Lab Agent: **38 passed**.
- Administrator Dashboard: **47 passed**.
- API integration smoke: **9/9 passed**.

The API smoke test started the real Central Server and Lab Agent in a temporary local test setup, enrolled an agent, delivered telemetry, checked persistence, authenticated an administrator, and rejected an invalid agent token. It did not test the user's VirtualBox guests or Windows host.

A Python startup hook printed a spreadsheet-runtime warmup warning during these commands; it did not cause any of the above test commands to fail.

The Windows/macOS login collection gaps and missing validated ML dataset/model remain open, as listed in `KNOWN_LIMITATIONS.md`.
