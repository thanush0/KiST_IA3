# Live gNB Load Update

- Preserved each site's configured load as `baseLoad`.
- Recomputed the displayed and published cell load after UE assignment using `baseLoad + 0.18 × connected UE count`, bounded to 5–98%.
- Space 1 inventory, selected-site details, radio estimates, and Space 2 telemetry consume the updated `site.load` value.
- Added a regression assertion for dynamic load publication.

This remains a synthetic educational load model, not measured operator traffic or a calibrated scheduler model.
