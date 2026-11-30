# Three-page live handover dashboard

The update adds three independent read-only analytics pages:

1. `http://localhost:5173/live-dashboard.html` — live network overview, A3 baseline targets, ML proposals, execution success/rejection counters and recent confirmations.
2. `http://localhost:5173/baseline-dashboard.html` — conventional A3 target candidates, 3 dB hysteresis and 1.8 s time-to-trigger, with a clear note that this branch is comparison-only and does not execute handovers.
3. `http://localhost:5173/ml-dashboard.html` — HandoverLLM evaluations, STAY/HANDOVER outputs, ML proposals, sent decisions, Space 1 successful/rejected execution confirmations, model coverage exclusions and evaluation readiness.

All three pages subscribe to the relay as `role=dashboard`. Space 1 telemetry and execution confirmations, plus Space 2 processed snapshot summaries, are forwarded read-only to this role. The dashboard does not send handover commands and does not change model thresholds, ReturnGuard, candidate eligibility or Space 1 validation.

## Metric definitions and limitations

- **A3 targets** are target candidates that satisfy the baseline hysteresis/TTT logic. They are not executed events because the A3 branch is comparison-only.
- **ML proposed targets** are model handover proposals in the latest processed snapshot.
- **Successful / rejected** counts come from Space 1 execution confirmations received while the dashboard is open.
- **Execution acceptance rate** is successful confirmations divided by decisions sent in the observed session. It is not model accuracy.
- **Accuracy, precision, recall, F1-score and false-handover rate** remain unavailable until independently labelled ground-truth outcomes are recorded. The UI explicitly avoids fabricating these values.
- Counters on these pages are live-session counters and reset when the dashboard is reloaded. Snapshot-level UE and target counts update with each Space 2 result.

## Run

Use the existing project launcher from the project root after activating the `ai` Conda environment:

```bash
npm run dev
```

The launcher starts the Python HandoverLLM bridge, WebSocket relay and Vite. Open any of the three URLs above. Keep Space 1 and Space 2 running so the dashboard receives telemetry and model summaries.
