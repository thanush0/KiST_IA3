# Final Cross-Validation Status — Latest4

## Validation performed against this exact source package

| Check | Result | Evidence |
|---|---|---|
| Project regression suite | PASS | `npm test`: 30/30 core checks and all appended regression checks passed |
| JavaScript syntax | PASS | `node --check` on Space 1, Space 2, dashboard, relay, launcher, Vite config and validation script |
| Python syntax | PASS | `py_compile` on the model bridge and bundled `ai_ran_llm` Python modules |
| Bundled model loads | PASS | Local bridge `/healthz` returned `ok`, checkpoint `city_radio_map_e3.pt`, CPU, 19 model cells |
| Model inference smoke test | PASS | `/v1/infer` returned a schema-valid trained-model result (`STAY` or `HANDOVER`) |
| ReturnGuard | PASS | Health and inference responses confirm ReturnGuard is enabled |
| Unsupported model cell | PASS | Serving cell 19 is returned as `UNSUPPORTED`, not passed to the model |
| ZIP integrity | PASS | Archive test completed without errors after packaging |
| Production Vite build | NOT VERIFIED | `node_modules/.bin/vite` is absent; `npm ci` timed out and offline install lacked cached packages |
| Full browser end-to-end | PENDING ON TARGET MACHINE | Requires installed browser dependencies and a live local run of Space 1, Space 2 and relay |

Repeatable model-bridge check:

```bash
npm run test:bridge
```

Full local verification:

```bash
npm ci
npm test
npm run test:bridge
npm run build
npm run dev
```

## Project behaviour and metric interpretation

- Space 1 is the source of simulated UE/gNB telemetry and remains responsible for validating target coverage and load before executing an ML decision.
- Space 2 is a separate page. It processes all UEs in each received snapshot; pagination changes only the displayed rows.
- A3 is a non-executing comparison baseline. Candidate and TTT-qualified counts are simulation observations; A3 execution success, failure and execution duration are correctly shown as not measured. This is not a dashboard defect: no A3 commands are sent to Space 1.
- HandoverLLM decision outputs are predictions. Space 1 confirmations are execution outcomes. The execution success rate is not model accuracy.
- Per-snapshot counts are accumulated observations; the same UE can appear in multiple snapshots. They are not unique UE counts.
- Inference timing is the local Space 2-to-model-service request duration when the model reports it. Execution duration is unavailable unless Space 1 includes a duration in its confirmation.

## Remaining work that cannot be completed honestly from this ZIP alone

1. **Geographic model-cell crosswalk:** the checkpoint has 19 synthetic training cells. GNB-01..GNB-19 are currently mapped to model cells 0..18 by ID order; GNB-20 is unsupported. The checkpoint does not provide a verified Coimbatore coordinate-to-cell crosswalk. Obtain original training cell coordinates/metadata or retrain/fine-tune using a Coimbatore-aligned dataset.
2. **Research-grade ML metrics:** no labelled held-out ground-truth dataset is bundled. Accuracy, precision, recall, F1 and calibrated prediction quality cannot be calculated from execution confirmations alone. Prepare a labelled dataset and evaluate on a UE/time-separated held-out test set.
3. **Radio realism:** gNB positions, coverage, UE movement, load and RF values are synthetic. The equations are illustrative and are not a calibrated 3GPP channel or operator measurement model.
4. **Temporal-domain alignment:** Space 1 publishes at about 850 ms while the checkpoint's training history stride is 200 ms. Retraining or resampling with documented timing is needed for comparable temporal context.
5. **Live browser integration:** complete the manual checklist on the target Kali machine after dependencies install. Verify map rendering, relay reconnect/replay, full UE flow, model bridge, decision validation and dashboard totals in a real browser session.
6. **External routing dependency:** OSRM is public and may rate-limit; fallback routes are explicitly illustrative. This is not guaranteed road-routing coverage for every UE.

## Verdict

The automated source/regression checks and local Python model-bridge smoke test pass. The bundled model is loadable and responds to inference requests. The project is **not yet research-grade validated or fully deployment-verified** because the production build/browser E2E, geographically valid cell mapping, calibrated radio model and labelled held-out evaluation remain outstanding. Do not describe those items as completed.
