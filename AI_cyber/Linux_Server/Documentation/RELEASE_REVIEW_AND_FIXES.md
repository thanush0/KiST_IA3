# Release 0.1.0 — Source review and patch notes

Reviewed the uploaded `InsiderGuard_AI_Unified_Release_v0.1.0.zip` and applied the following targeted fixes.

## Fixes applied

1. **User pseudonym attribution**
   - `pseudonymous_user(name=None)` now correctly means that no user identity is available and returns `None`.
   - `make_event()` explicitly resolves the current OS/service-session user before pseudonymising it.
   - This prevents an unavailable identity from being silently replaced with the process account.

2. **ML feature validation**
   - Model metadata now rejects empty, invalid, or duplicate feature names.
   - Inference rejects missing required features, non-numeric values, booleans, NaN, and infinite values.
   - Missing model inputs are no longer silently filled with zero. The existing engine fallback to the transparent rules baseline remains in place.
   - The toy model tests exercise loading mechanics only; they are not evidence of threat-detection accuracy.

## Validation performed after fixes

| Component | Result |
|---|---:|
| Central Server tests | 37 passed |
| Lab Agent tests | 38 passed |
| Administrator Dashboard tests | 47 passed |
| Total component tests | 122 passed |

Tests were run in the available Linux/Python environment. The environment emitted a spreadsheet-runtime warmup warning during Python startup, but all three pytest runs completed successfully.

## Important remaining limitations

- The supplied release still has **no Windows Security Event Log login collector**. `login_monitor.py` returns no Windows sources; Windows login activity is therefore not measured by this release. The Windows agent's other collectors may still send their own supported event types.
- macOS login monitoring is also not implemented.
- No labelled, representative insider-threat dataset or validated production model is included. The Central Server uses its rules baseline unless a trusted compatible model artifact and metadata are supplied.
- The ML adapter is now strict about supplied inputs, but the current agent telemetry does not provide a complete, validated feature vector for the Dashboard's eight-feature training schema. Do not claim that model integration or model accuracy is established.
- Windows service installation, actual Windows Event Log permissions, physical USB behaviour, VirtualBox networking, reboot persistence, HTTPS reverse-proxy configuration, load tests, and penetration tests were not tested in this Linux container.
- This remains an integrated educational/lab prototype, not a production security monitoring deployment.

## Operator guidance

Use the `Documentation/KNOWN_LIMITATIONS.md` and the root `README.md` before deployment. Configure strong secrets, use HTTPS for any network beyond an isolated trusted lab, restrict enrollment, and deploy only on systems for which monitoring is explicitly authorised.
