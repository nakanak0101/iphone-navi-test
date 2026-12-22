# Combined Run #169 test candidate

This branch assembles three independently reviewed candidate changes solely to reduce repeated physical-device package swaps:

1. raw routing metadata is preserved before the parsed graph object is released (critical regional-load defect);
2. GPS fixes are sent to the MapLibre renderer when that renderer is visible in Safe Mode, with the existing 2D fallback retained;
3. corrupted Safe Mode legend text is corrected and the unavailable CSR runtime hint is removed.

The source fixes remain independently tracked in PRs #63, #66 and #67. This branch is a test-only package assembler; it does not merge or replace those PRs. Before upload, all three patchers are applied twice, regression tests run, build-info runtime hashes are regenerated after the final patch, and the complete catalog / PMTiles chunk / runtime JS verification runs.

The output is not a release. It must be tested on a physical iPhone before any production integration is considered. Record results in docs/DEVICE_MEASUREMENT.md. Do not infer iPhone OOM or background continuity from the CI run.
