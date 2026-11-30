# Known Limitations and Production Gaps

- The dashboard has Central Server mode as its default, but its legacy standalone backend remains in the package for backward compatibility.
- Central Server authorization currently has one ADMIN role; fine-grained server-side RBAC is not implemented.
- Administrator bearer-token revocation is not implemented.
- TLS is not terminated/enforced by this application package. Production must deploy behind a trusted HTTPS reverse proxy and configure agent verification.
- No trained ML model, training dataset, preprocessing artifact, or validated model metrics are included. The default detection is rules-only.
- Rule scores are 0–100 points, not probabilities, and have not been validated against a representative labelled dataset.
- Duplicate hostname re-enrollment creates another agent row.
- Linux login monitoring is best-effort; Windows Security Event Log and macOS login sources are not implemented in this release.
- Real Windows/macOS/systemd/launchd installation tests were not available in the validation container.
- E2E dashboard testing uses Streamlit AppTest, not a real browser.
- Load testing, penetration testing, multi-host testing, and real USB hardware testing have not been performed.
- Dependency pins have been added for this release; the pinned Streamlit version could not be installed/tested in this offline environment. The agent has a standard-library polling fallback; watchdog is optional for native filesystem event notifications.
- Agent and dashboard tests could not be fully rerun in this environment because Streamlit and watchdog were not installed.
