# Space 1 ↔ Space 2 telemetry and handover accounting fix

## Changes
- Space 1 now publishes a telemetry snapshot on an independent 900 ms heartbeat. Pausing UE mobility no longer stops Space 1 → Space 2 telemetry.
- Space 1 publishes immediately after the WebSocket relay reconnects, then resumes the heartbeat.
- Space 2 updates its freshness indicator immediately when a new Space 1 snapshot arrives and clears the stale warning without waiting for model inference to finish.
- Space 2 reports the age of the last received packet when telemetry becomes stale.
- Confirmation IDs are deduplicated.
- Actual `HANDOVER_EXECUTED` events are counted separately from `ALREADY_SERVING` acknowledgements and rejected decisions. This prevents an already-connected UE from inflating the executed-handover count.
- The transmitted-decision KPI is explicitly labelled as a total; proposed ML targets remain a per-snapshot count.
- Existing map, mobility, radio simulation, gNB sites, model inference, physical target filtering, Space 1 validation, and separate Space 1/Space 2 pages are retained.

## Validation
- `npm test`: 39 checks passed (30 core checks plus 9 regression checks).
- JavaScript syntax checks passed for `src/main.js` and `src/space2.js`.
- The production Vite build was not run in this workspace because dependencies are not installed here. Run `npm install` before `npm run build` on the local machine.

## Important model limitation
The trained checkpoint still has 19 cell identities. The current GNB-01..GNB-19 ID-order mapping is provisional and is not a geographic calibration of the Coimbatore sites. GNB-20 remains unsupported by this checkpoint.
