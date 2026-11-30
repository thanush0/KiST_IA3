# Synthetic radio and coverage consistency update

## Changes
- Replaced the previous steep synthetic path-loss slope, which drove ordinary city distances to the -125 dBm clamp, with a smoother illustrative distance model. RSRP is now bounded at -120 dBm and remains distance-sensitive across typical site distances.
- Updated both the Space 1 radio table and Space 1 → Space 2 telemetry to use the same synthetic equations for RSRP, RSRQ, SINR and RSSI.
- Space 1 now publishes `CONNECTED` only when the selected serving gNB is within its configured coverage radius; otherwise it reports `OUT_OF_COVERAGE` rather than silently marking every UE connected.
- Aligned Space 1 execution coverage with the same configured radius used by candidate eligibility. Removed the extra 1.2× execution allowance.
- Preserved the 20 site coordinates, configured coverage radii, map presentation, independent Space 2 page, HandoverLLM integration, ReturnGuard, and Space 1 execution authority.

## Validation
- `npm test`: 42 checks passed (30 core + 12 regression checks).
- JavaScript syntax checks passed for `src/main.js` and `src/space2.js`.
- Production Vite build not run in this workspace because dependencies are not installed here. On Kali, run `npm install` followed by `npm run build`.

## Interpretation and limitations
- These are synthetic educational radio estimates, not calibrated 3GPP propagation, measured RF values, or operator telemetry.
- The model-cell mapping remains provisional: GNB-01..GNB-19 map by ID order to checkpoint cells 0..18; GNB-20 remains unsupported. This is not geographic calibration.
- The update makes radio and coverage decisions internally consistent; it does not guarantee that every UE has an eligible neighbour. Out-of-coverage UEs are now explicitly identified rather than falsely labelled connected.
