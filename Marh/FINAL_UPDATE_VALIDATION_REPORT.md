# Final Project Update and Cross-Validation Report

## Completed in this update

- Corrected dashboard session accounting: Space 2's sent-decision counter is persisted across page reloads; the dashboard adds counter deltas rather than taking a maximum of a resettable counter.
- Resets the persisted Space 2 sent counter when the Space 1 telemetry sequence restarts.
- Keeps execution confirmations deduplicated by decision identifier and ensures resolved confirmations cannot exceed the displayed sent count.
- Added measured client-side model request/inference duration to each Space 2 diagnostic snapshot so the dashboard can calculate average inference time.
- Restored three genuinely separate dashboard views: Overview, A3 baseline and HandoverLLM. The A3 and ML pages no longer redirect to the overview.
- Applied a coordinated light theme with distinct blue, teal, amber and violet component accents to Space 1 and Space 2.
- Retained Space 1's Coimbatore map, 20 simulated gNBs, UE mobility, radio telemetry and controls.
- Retained Space 2 as a separate no-map page, with paginated UE results and the same telemetry snapshot feeding both A3 and ML branches.
- Kept A3 comparison-only and kept Space 1 execution validation / ReturnGuard in place.

## Cross-validation

- `npm test`: **30/30 core checks passed**, plus all regression checks including the new session-accounting, dashboard-view, inference-timing and light-theme checks.
- `node --check`: passed for `src/main.js`, `src/space2.js`, `src/live-dashboard.js`, `server/realtime.js`, `scripts/start-local.js`, `vite.config.js` and `tests/validate-project.mjs`.
- ZIP integrity: verified after packaging.

## Metrics interpretation

- A3 candidate and TTT totals are observations summed across snapshots, not unique UEs.
- Model STAY/HANDOVER and model-evaluation totals are also summed across snapshots; the same UE can appear repeatedly as it moves.
- Execution success rate is Space 1 command completion among resolved confirmations, not model accuracy.
- A3 execution success/failure/duration are unavailable because the baseline is not executed.
- Average inference time is now measured around the Space 2 → local model-service request. Execution duration remains unavailable unless Space 1 supplies a duration field in its confirmation.

## Known research and environment limitations

- The included HandoverLLM checkpoint supports 19 synthetic cells. GNB-01..GNB-19 map provisionally by ID order; GNB-20 is excluded. This is not a geographically calibrated Coimbatore crosswalk.
- UE paths, gNB positions, RF measurements and loads are simulated, not operator network measurements.
- No labelled held-out ground truth is included, so accuracy, precision, recall and F1 must not be claimed.
- Production build could not be verified in this environment because the local Vite executable is unavailable (`vite: not found` / not executable). Browser end-to-end validation must be completed on the target Kali machine after dependency installation.

## Final local verification

```bash
npm install
npm test
npm run build
npm run dev
```

Open:
- Space 1: `http://localhost:5173/`
- Space 2: `http://localhost:5173/space2.html`
- Overview dashboard: `http://localhost:5173/live-dashboard.html`
- A3 dashboard: `http://localhost:5173/baseline-dashboard.html`
- HandoverLLM dashboard: `http://localhost:5173/ml-dashboard.html`

Run only one project instance on relay port 8787 at a time. Start Space 1 before Space 2.
