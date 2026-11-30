# Validation run results

Date: 2026-11-20

## Automated source validation

Command: `node tests/validate-project.mjs`

Result: **25/25 checks passed**.

The checks cover the retained Space 1 map and 20-site deployment, geographic gNB markers, independent Space 2 page, absence of a Space 2 map and handover event-history panel, all-UE processing, independent normal and proposed-model branches, shared telemetry, paginated result display, ML decision relay, Space 1 target validation, and confirmation flow.

JavaScript syntax checks also passed:

- `node --check src/space2.js`
- `node --check src/main.js`
- `node --check server/realtime.js`

## Build limitation in this environment

`npm install --no-audit --no-fund` did not complete before the execution time limit, so dependencies were not installed here. Consequently, `npm run build` and a live browser/relay test were not run in this environment. Run those checks locally after `npm install`.

## Uploaded standalone Space 2 HTML

The separately uploaded `space2.html` is byte-for-byte identical to the `space2.html` included in the project ZIP. No replacement was necessary.

## Important model limitation

The package now bundles the trained `city_radio_map_e3.pt` checkpoint and matching HandoverLLM source. A Python API smoke test successfully loaded the checkpoint and returned a real inference response. Full browser/relay execution has not been tested in this environment. See README.md for the 19-cell mapping, unknown radio-map context and telemetry-cadence limitations.
