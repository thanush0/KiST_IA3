# HandoverLLM probability and context diagnostics

## What the original checkpoint requires
The original `city_radio_map_e3.pt` checkpoint stores `use_radio_map: true`, `use_position: false`, and `use_trajectory: false` in its `obs_cfg`. The tokenizer therefore expects two radio-map context tokens per reported neighbour: `map_gain_now` and `map_gain_ahead`.

The current Space 2 request schema supplies serving/neighbour RSRP histories, SINR and speed, but does not supply either radio-map context field. `report_to_observation()` consequently leaves context unknown and the tokenizer encodes those fields as `<unk>`. This is an input-distribution mismatch, not evidence that the model itself is broken.

The bundled `data/city/location_service/radio_map.npz` is learned on the checkpoint's synthetic 19-cell hexagonal simulation. It is not a Coimbatore radio map. The current GNB-01..19 ID-order mapping is provisional and not geographically calibrated. Do not query that synthetic map with Coimbatore coordinates or invent map gains from measured RSRP; that would create misleading context.

## What this update changes
- Adds a probability diagnostic line to the local HandoverLLM terminal output: mean/min/max `P(STAY)`, mean/max total `P(HO action)`, mean/max best-neighbour `P(HO,target)`, and the active threshold.
- Extends `/healthz` with checkpoint observation configuration, validation metrics, epoch, and explicit flags stating that radio-map context is required but not supplied by the current API.
- Does **not** change the 0.50 decision threshold, ReturnGuard, candidate eligibility, model outputs, or Space 1 execution rules.

## Why the threshold is unchanged
The original library's report API defaults to a 0.35 handover threshold, while this integration currently uses 0.50. That difference may contribute to all-STAY outcomes, but lowering it without replaying labelled, deployment-relevant data would be an unvalidated policy change. Capture the new probability diagnostics first, then calibrate against a labelled evaluation set with explicit false-handover and missed-handover costs.

## Validation
The project test suite includes a check for the new diagnostics. Run:

```bash
npm test
npm run build
npm run dev
```

The full browser-side end-to-end run still needs to be repeated on the user's Kali system after replacing the project folder.
