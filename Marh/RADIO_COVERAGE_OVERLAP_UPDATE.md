# Radio coverage overlap update

## Why this change was made
The previous 0.85–1.20 km illustrative radii left most moving UEs with no neighbouring cell inside the configured coverage boundary. Space 2 correctly filtered those cells, so the real HandoverLLM frequently received no neighbour candidates and returned STAY.

## What changed
- All 20 simulated gNB sites now use a 2.5 km illustrative coverage radius.
- The same `site.radius` value drives the displayed coverage circles, Space 1 radio `inCoverage` state, telemetry `coverage_radius_m`, and Space 1 execution validation.
- Space 2 continues to pass only physically eligible, available, non-overloaded neighbours to the trained model.
- Space 1 remains the final authority and still rejects out-of-coverage, unavailable, or overloaded targets.
- This is a configurable synthetic urban-macro scenario, not measured Coimbatore operator coverage or a calibrated propagation model.

## Validation
- `node tests/validate-project.mjs`: 43 checks passed.
- Browser build was not run in this environment because project dependencies are not installed here. Run `npm install` and `npm run build` locally if you need a production build.
