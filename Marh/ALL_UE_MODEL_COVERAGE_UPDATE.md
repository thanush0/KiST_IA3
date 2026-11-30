# All-UE classification and model coverage update

## What this update changes
- Space 1 telemetry still supplies the complete UE population and all gNB records to Space 2.
- A3 continues to evaluate every received UE using the shared Space 1 measurements.
- Space 2 now explicitly classifies every UE before model inference and reports the number actually submitted to HandoverLLM separately from the total UE population.
- The model exclusion diagnostics now separate unsupported serving-cell mapping, missing serving-cell measurement, no mapped neighbour, and no physically eligible mapped neighbour.
- The ML evaluated KPI now displays the actual number of UEs with successful model results, not the total received UE count.
- The model receives up to four strongest physically eligible mapped neighbours per UE, matching the checkpoint's existing input schema.

## Model limitations retained intentionally
The bundled checkpoint supports 19 synthetic cells. The provisional ID mapping covers GNB-01 through GNB-19; GNB-20 is excluded from model inference. This update does not invent a twentieth trained cell, remap GNB-20 to another cell, or claim geographic calibration. Supporting all 20 gNBs in ML requires a correctly defined 20-cell mapping and a checkpoint trained or adapted for that topology.

## Validation
`npm test` passes 30 core checks and 17 regression checks. `node --check src/space2.js` passes.
