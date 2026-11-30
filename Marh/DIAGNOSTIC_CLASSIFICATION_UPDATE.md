# Space 2 Decision Classification Update

## Changes
- Added snapshot counters for model-evaluated UEs, explicit model STAY decisions, model HANDOVER decisions, and model inference errors.
- Added per-UE result labels for `MODEL STAY`, `Unsupported serving cell`, `No eligible neighbour`, and model inference errors.
- Kept target proposal, eligibility/queueing, Space 1 execution confirmation, and rejection accounting separate.
- Added visual distinction for STAY and input-exclusion states in the Space 2 table.
- Added regression coverage for these classifications.

## Preserved constraints
- Space 1 and Space 2 remain separate pages.
- Space 1 remains the final handover execution authority.
- The normal/A3 branch remains comparison-only.
- HandoverLLM only receives physically eligible candidate neighbours.
- The 19-cell checkpoint mapping remains provisional and GNB-20 remains unsupported; no geographic calibration is claimed.

## Validation
- `npm test`: 30 original checks plus all extended regression checks pass.
- `node --check src/space2.js`: pass.
- `python -m py_compile server/handoverllm_bridge.py`: pass.
- A Vite production build was not run in this environment because dependencies are not installed here; run `npm install` then `npm run build` locally.
