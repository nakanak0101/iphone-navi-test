# Combined Run #169 test candidate

This branch assembles three independently reviewed candidate changes solely to reduce repeated physical-device package swaps:

1. raw routing metadata is preserved before the parsed graph object is released (critical regional-load defect);
2. GPS fixes are sent to the MapLibre renderer when that renderer is visible in Safe Mode, with the existing 2D fallback retained;
3. corrupted Safe Mode legend text is corrected and the unavailable CSR runtime hint is removed.

The source fixes remain independently tracked in PRs #63, #66 and #67. This branch is a test-only package assembler; it does not merge or replace those PRs. Before upload, all three patchers are applied twice, regression tests run, build-info runtime hashes are regenerated after the final patch, and the complete catalog / PMTiles chunk / runtime JS verification runs.

The output is not a release. It must be tested on a physical iPhone before any production integration is considered. Record results in docs/DEVICE_MEASUREMENT.md. Do not infer iPhone OOM or background continuity from the CI run.


## Service Worker cache invalidation

The derived test package bumps the Service Worker cache key from `iphone-navi-shell-v164-offline` to `iphone-navi-shell-v165-offline`. The earlier app.js-only candidate left `sw.js` byte-identical to Run #169, so an iPhone that already had the v164 worker could continue receiving the pre-fix cached `js/app.js`. The version bump causes the browser to install a distinct worker; its existing activation cleanup removes the prior `iphone-navi-shell-v16*` cache. This is a test-candidate-only change and is not a production release.
