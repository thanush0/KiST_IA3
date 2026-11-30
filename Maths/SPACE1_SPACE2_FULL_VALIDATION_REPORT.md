# Space 1 + Space 2 Validation Report

Validation target: `Coimbatore_5G_RAN_Space2_All_UE_No_Map_No_History.zip`

## 1. Automated checks

- Existing project validation script: **30/30 passed**.
- JavaScript syntax checks: **6/6 passed** for `src/main.js`, `src/space2.js`, `server/realtime.js`, `scripts/start-local.js`, `vite.config.js`, and `tests/validate-project.mjs`.
- Source-level checks confirm the separate Space 1 and Space 2 pages, original MapLibre tower markers, all-UE iteration, shared snapshot use, paginated results table, batched decisions/confirmations, and no map or handover-history panel in Space 2.

## 2. Build and runtime status

- Production build: **NOT VERIFIED** in this environment. The ZIP does not include `node_modules`; `npm run build` therefore reports `vite: not found`.
- Dependency installation: attempted, but `npm install` timed out in this environment.
- Browser end-to-end test: **NOT RUN**. A successful source test is not proof that the local browser, WebSocket relay, and both pages work together at runtime.
- On Kali, run `npm install`, `npm test`, `npm run build`, and then `npm run dev` to complete local build/runtime validation.

## 3. Functional findings from source inspection

### Passed by source inspection

- Space 1 publishes UE and gNB snapshots over the local WebSocket relay.
- Space 2 receives each snapshot and loops over every UE record before paginating the display table.
- The normal and ML branches consume the same UE/gNB snapshot.
- The normal branch is comparison-only; only ML recommendations are sent to Space 1.
- Space 1 returns execution confirmations for individual and batched decisions.
- The actual bundled `city_radio_map_e3.pt` checkpoint is loaded through the local Python bridge; source-level checks cover the API, history builder, ReturnGuard and model mapping.
- Performance metrics requiring labelled ground truth are not fabricated.

### Issues requiring correction before claiming full functional validation

1. **Synthetic radio model saturation:** `radioForSite()` uses `-40 - (38 + 32*log10(distance/10)) - 0.1*load`, clamped at `-125 dBm`. At typical configured loads, the value reaches the floor at roughly 0.2 km. This explains why many UEs display `-125 dBm`; it is a property of the current illustrative model, not evidence of measured 5G signal levels.
2. **Serving-cell assignment and connectivity label:** Space 1 assigns the nearest gNB as `u.site`, while the published `connectivity_status` is always `CONNECTED`. A UE can therefore be labelled connected even when the nearest site's computed distance is outside its configured coverage radius.
3. **Coverage validation mismatch:** Candidate filtering uses the candidate's `in_coverage` flag, but Space 1's execution check accepts a target up to `1.2 × coverage radius`. The candidate-stage and execution-stage coverage rules are not identical.
4. **Static gNB load:** `network_load_pct` is published from the fixed `site.load` value. UE counts are updated separately; the published load is not recalculated from the live UE population.
5. **Road-routing fallback:** Route requests are cached with a maximum of 24 unique route keys. After that limit, `prepareRoute()` uses the labelled illustrative fallback route. Therefore, not every UE is guaranteed to follow an OSRM road route.
6. **Normal handover outcome:** The baseline requires a neighbour to exceed serving RSRP by at least 3 dB, meet its signal/availability/load checks, and remain qualified for 1.8 seconds. A zero-target snapshot can occur; it is not by itself proof of a broken algorithm. Dynamic TTT behavior still needs a browser run with changing UE measurements.
7. **Model-domain limitation:** The bundled checkpoint was trained with 19 synthetic hexagonal cells while the Digital Twin has 20 illustrative sites. GNB-01 through GNB-19 map to model cell IDs 0–18 in stable ID order; GNB-20 is excluded. The mapping is not geographically calibrated. The checkpoint expects radio-map context, but the packaged synthetic map is not calibrated to Coimbatore coordinates, so radio-map context is currently unknown. Space 1 snapshots are about 850 ms apart, rather than the 200 ms history stride used in training.

## 4. Overall verdict

**Automated source checks: PASS.**

**Production build and browser end-to-end validation: PENDING.**

**Research-grade radio/ML validity: NOT ESTABLISHED.** The current network and radio values are explicitly simulated/illustrative. The trained checkpoint is bundled and its Python inference bridge has been exercised with a synthetic API test; full live browser integration still requires local `npm install` and manual run-through. The findings above should be corrected or explicitly documented before reporting experimental performance.

## 5. Kali Linux validation commands

```bash
cd ~/Downloads/zips/Coimbatore_5G_RAN_Digital_Twin_Space2_All_UE
npm install
npm test
npm run build
npm run dev
```

Use only one project instance on WebSocket port `8787` at a time. Open Space 1 at `http://localhost:5173/` and Space 2 at `http://localhost:5173/space2.html`.
