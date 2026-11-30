# Coimbatore 5G RAN Digital Twin — Full Local Project

This package is a complete runnable Vite + MapLibre project based on the current Coimbatore RAN Digital Twin feature set.

## Included
- Geographic Coimbatore map using OpenFreeMap / OpenStreetMap-derived tiles.
- Conceptual Coimbatore city cutout with a surrounding ocean visual mask (presentation effect only).
- 20 simulated gNB sites, each with a distinct colour, map-native geographic marker layer and individual circular coverage boundary. gNB markers remain anchored to latitude/longitude while panning, zooming, rotating and tilting the map.
- 2D / 3D map perspective, zoom, pan, building extrusion toggle, coverage and label controls.
- UE population selector: 100, 250, 500 or 1,000.
- Citywide UE locations, movement trails and serving-cell handover events.
- Daily trip scheduler with configurable start time, departure gap and driving/cycling/walking mode.
- OSRM public road-routing requests for origin/destination pairs; an explicitly labelled illustrative fallback is used if routing is unavailable.
- Radio estimates: path loss, RSRP, RSRQ, SINR and RSSI.
- gNB inventory and selected-site details; clicking a map marker selects its inventory record.

## Requirements
- Node.js 18+ (Node.js 20 LTS recommended)
- npm
- Internet connection for map tiles, font loading and public routing requests

## Run on Kali Linux / Ubuntu
```bash
unzip Coimbatore_5G_RAN_Digital_Twin_Full.zip
cd Coimbatore_5G_RAN_Digital_Twin_Full
npm install
npm run dev
```
Open the URL printed by Vite, normally `http://localhost:5173`.

## Build for production
```bash
npm run build
npm run preview
```
The production build is created in `dist/`.

## Important simulation notes
- gNB locations, site loads, coverage radii, UE population and RF values are illustrative.
- The city island/ocean is a visual mask; Coimbatore is inland and is not geographically surrounded by sea.
- Road routes are requested from the public OSRM demo service. It can rate-limit requests or be unavailable. In that case the app uses a simple illustrative fallback route and labels it accordingly.
- The app is not connected to a mobile operator, real gNBs, live UE devices, or live RF telemetry.
- The radio equations are simplified teaching estimates, not a calibrated 3GPP channel model.
- 1,000 UE markers are rendered as a lightweight GeoJSON layer to keep the map responsive. The schedule table displays a representative subset.

## Project structure
```
index.html
package.json
vite.config.js
src/
  main.js
  styles.css
tests/
  manual-test-checklist.md
```


### gNB tower markers

The 20 simulated gNB sites are rendered as coloured radio-tower symbols in a MapLibre symbol layer backed by geographic GeoJSON coordinates. The tower symbols and their labels remain anchored to latitude/longitude as the map is panned, zoomed, rotated or tilted. Click a tower symbol to select its inventory record.


## Space 2 integration (separate page; Space 1 appearance preserved)

This package is based on the original uploaded Space 1 source. Its existing MapLibre map, coloured SVG tower icons, coverage layers, inventory, UE mobility engine, radio calculations and styling are retained. Space 2 is a separate HTML entry point at `/space2.html`; the two pages exchange data through a local WebSocket relay on port 8787.

### Start on Kali Linux
```bash
npm install
npm test
npm run dev
```
Open the exact Vite URL printed in the terminal:
- Space 1: `http://localhost:5173/`
- Space 2: `http://localhost:5173/space2.html`

If Vite selects another port because 5173 is occupied, use that same port for both pages. Keep the terminal running; the launcher starts the relay and Vite together.

### Data and handover
Space 1 publishes UE positions, speed/direction, serving and neighbouring gNBs, candidate measurements for every configured gNB, synthetic RSRP/RSRQ/SINR/RSSI, load, coverage and timestamps. Space 2 runs the conventional comparison on the same snapshot. Space 1 validates any proposed target for availability, load and coverage before executing and confirming it.

### Trained HandoverLLM integration

The project now bundles the actual `city_radio_map_e3.pt` checkpoint and the matching `ai_ran_llm` inference package under `handoverllm/`. Space 2 calls a local Python inference bridge (`server/handoverllm_bridge.py`) which loads this checkpoint with PyTorch. It does not use the old example linear-ranker adapter.

The bridge:
- Builds five-sample serving-cell and neighbour RSRP histories per UE from successive Space 1 telemetry snapshots.
- Evaluates the four strongest mapped neighbour cells using the trained HandoverLLM.
- Applies the model's ReturnGuard logic: 2-second return window, 0.9 probability threshold, 5 dB stronger-cell margin, and -6 dB rescue-SINR bypass.
- Returns model decisions to Space 2. Space 2 sends only proposed ML handovers to Space 1; Space 1 remains responsible for validating coverage, availability and load and returning execution confirmations.
- Runs on CPU by default. A CUDA driver warning does not prevent CPU inference.

### Important model-domain limitations

The bundled checkpoint was trained with a 19-cell hexagonal simulator. The Digital Twin contains 20 illustrative Coimbatore sites. For this initial integration, GNB-01 through GNB-19 are mapped in stable ID order to model cell IDs 0 through 18; GNB-20 is deliberately excluded from model inference. A UE currently served by GNB-20 is shown as outside the model's supported cell map and will not receive an ML handover command. This mapping is an engineering bridge, not a geographically calibrated correspondence between the two deployments.

The checkpoint configuration enables radio-map context, but its supplied synthetic radio map is not calibrated to the Coimbatore Digital Twin's geographic coordinates and gNB placement. Therefore, live requests currently provide unknown radio-map context rather than falsely presenting the synthetic map as Coimbatore data. Space 1 telemetry is published at approximately 850 ms intervals, while the model was trained with 200 ms-spaced history samples. Five real snapshots are used; the temporal spacing differs from training and must be considered when interpreting predictions.

The Space 1 radio measurements, gNB locations, loads and UEs are illustrative simulator data, not real operator telemetry. This integration is a local digital-twin simulation, not a connection to physical 5G infrastructure.

### Run on Kali Linux

Activate the same Conda environment in which `ai-ran-llm` and PyTorch are installed, then start the project:

```bash
conda activate ai
cd ~/Downloads/zips/Coimbatore_5G_RAN_Digital_Twin_Space2_All_UE
npm install
npm test
npm run dev
```

The launcher starts three local services:
- HandoverLLM inference bridge: `http://127.0.0.1:8081`
- Space 1 ↔ Space 2 WebSocket relay: `ws://localhost:8787`
- Vite development server: the URL printed in the terminal (normally port 5173)

Open Space 1 at `/` and Space 2 at `/space2.html` using the same Vite host and port. If the model bridge fails to load, check that the active `python` command is from the `ai` Conda environment and that PyTorch is installed there.

## Space 2 all-UE comparison

Space 2 remains a separate page with no map and no handover event-history panel. The conventional A3 method remains an independent comparison baseline. The proposed branch uses the bundled trained HandoverLLM and ReturnGuard. The table is paginated for display only. Space 1 validates and executes the ML proposals and sends confirmations back to Space 2. No ML accuracy, precision, recall or F1 is claimed without labelled ground truth.


## Transmission diagnostics update

Space 2 now includes a per-snapshot diagnostic breakdown for ML proposals:
proposed targets, queued decisions, outside-coverage blocks, unavailable and
overloaded targets, cooldown, relay-offline, unsupported model cells, and
proposals that did not request a handover. These counters explain local
pre-transmission filtering; they do not weaken Space 1's final coverage/load
validation or change the independent Space 1 / Space 2 page architecture.

After extracting, run `conda activate ai`, `npm install`, `npm test`, and
`npm run dev`. Open Space 1 at `/` and Space 2 at `/space2.html`.


## Engineering status and limitations (latest source review)

The current Space 1 implementation uses a non-saturating illustrative RSRP distance model, derives connectivity from the serving-cell coverage test, updates gNB load from the live UE population, and publishes that load in telemetry. Candidate filtering and Space 1 execution use the same configured coverage radius. These are simulator consistency improvements, not calibrated RF measurements.

**Cell identity warning:** the checkpoint contains model/simulator configuration but no verified Coimbatore site-coordinate table or cell-identity crosswalk. Consequently, GNB-01..GNB-19 are associated with model cells 0..18 only by stable ID order, and GNB-20 is unsupported. This is a provisional software adapter, not a geographically valid mapping. Do not interpret its output as a validated Coimbatore-specific prediction. A valid mapping requires the original training cell metadata/cell coordinates or retraining/fine-tuning with a Coimbatore-aligned dataset.

**Evaluation warning:** the checkpoint's stored validation metrics belong to its original synthetic training/validation setup. They are not performance measurements on this Digital Twin. The project does not claim accuracy, precision, recall, F1, or latency on Coimbatore without labelled held-out ground truth and a timed end-to-end evaluation.

Latest source validation command:
```bash
node tests/validate-project.mjs
```
