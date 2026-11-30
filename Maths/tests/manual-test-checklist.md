# Manual integration checklist

1. Start the local relay and Vite application.
2. Open Space 1 and Space 2 in separate tabs using the same Vite port.
3. Confirm Space 1 retains the original tower-marker map and shows Space 2 connected.
4. Confirm Space 2 contains no map and no handover event-history panel.
5. Confirm Space 2 receives the complete UE list and all gNB measurements.
6. Confirm both conventional and proposed ML branches process the same complete UE snapshot.
7. Confirm the per-UE table pagination changes only the visible rows, not the processed UE count.
8. Start the project from the `ai` Conda environment and confirm the local HandoverLLM bridge reports healthy on port 8081.
9. Confirm Space 2 reports the trained city-aware checkpoint as active and builds five-sample histories for supported UEs.
10. Confirm GNB-01 through GNB-19 are mapped to model cells 0–18 and UEs served by GNB-20 are marked unsupported.
11. Confirm the ML branch uses the trained HandoverLLM and ReturnGuard; the normal A3 branch remains comparison-only.
12. Confirm only ML decisions are sent to Space 1 and Space 1 validates coverage, availability and load before returning confirmations.
13. Confirm inference-service failure disables ML decisions without affecting Space 1 or the normal comparison branch.
10. Confirm Space 1 validates batch targets, executes valid UE handovers, and returns batch confirmations.
11. Confirm Space 2 aggregate successful/rejected counts update without an event-history list.
12. Confirm the normal method never sends commands to Space 1.
