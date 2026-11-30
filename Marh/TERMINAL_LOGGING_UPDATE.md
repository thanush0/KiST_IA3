# Terminal logging update

This update forwards Space 2 browser runtime events through the existing WebSocket relay so they appear in the same terminal running `npm run dev`.

## Run

```bash
conda activate ai
cd ~/Downloads/zips/Coimbatore_5G_RAN_Digital_Twin_Terminal_Logs
npm install
npm test
npm run dev
```

Keep the terminal open. Open Space 1 at `http://localhost:5173/` and Space 2 at `http://localhost:5173/space2.html`.

## Expected terminal events

- Launcher startup and child process status
- Space 1 / Space 2 WebSocket connections
- Periodic Space 1 telemetry forwarding
- HandoverLLM inference counts, supported/unsupported UEs, HANDOVER/STAY counts and latency
- Space 2 snapshot totals and per-reason blocked counts
- ML decision batches forwarded to Space 1
- Space 1 success/rejection confirmations

Space 2 browser events are sent as `space2-runtime-log` messages to the relay. The relay prints them to the launcher terminal. This does not weaken target coverage, availability, load, or cooldown validation. Space 1 and Space 2 remain separate pages; the Space 1 map is unchanged.
