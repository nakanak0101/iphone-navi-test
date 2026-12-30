# MapLibre initialization serialization (PR-M)

## Before / After
- Before: init() removed the current map and started a new asynchronous PMTiles header/map load on every call. Two concurrent calls could both progress past await points, replace the shared module-level map reference, and allow a stale load callback to set ready=true or install layers against the wrong map.
- After: an identical in-flight region/source request returns the same init Promise. If the same source is already ready, its existing result is reused. A different region/source waits for the current initialization to settle, then replaces the map serially.
- ready becomes true only after the candidate MapLibre instance emits load and is still the module's current map.
- Load failure removes the failed candidate, clears ready/current result, and allows a clean retry. The public init(region, blob) API remains unchanged.
- No app startup ordering, Safe Mode policy or PMTiles storage format is changed.

## Tests
- tests/maplibre-init-serialization.test.js: fake PMTiles header and MapLibre load/error events cover duplicate same-source init, ready-map reuse, different-source serialization, failed-map cleanup and retry.
- tests/test_maplibre_init_patch.py: source contract, idempotency and fail-closed partial patch.
- Existing PR-D MapLibre GPS follow/locate and GPS diagnostic regressions are re-run.
- Runtime JavaScript syntax, BUILD_ID/build-info regeneration and extracted-ZIP verification run in CI.

## Not verified
The race has not been reproduced on a physical iPhone; this PR addresses the concurrency visible in the asynchronous source. Real Safari/MapLibre event scheduling and visual recovery after a failed tile load remain device-only tests.

SchemaVersion 3 JSON.gz, IndexedDB records, Safe Mode, MapLibre/PMTiles protocol, GPS layers and routing semantics are preserved. Draft only; no deployment.
