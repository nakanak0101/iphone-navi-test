# Boot and GPS marker diagnostics — 2027-01-01

Status: isolated Draft test candidate stacked on PR #97. No merge or deployment.

## Findings addressed
1. `markerRendered=null` previously became `not-rendered` because the status check required literal true. A pending MapLibre idle/render probe is now shown as **確認待ち**. No GPS callback is **未測位**. A definitive on-screen query without a feature remains NG; off-screen is reported separately.
2. PR #97 interpolates the displayed GPS marker, while the previous diagnostic projected the next GPS target. The render probe now checks `displayedGpsPosition || lastGpsPosition`, so it examines the visible marker position during animation.
3. A stale boot marker previously retained only its last phase and cumulative retry count. The additional diagnostic records a fixed allow-listed failure code/phase and bounded elapsed time in the current phase. It never persists arbitrary exception messages, addresses, coordinates, route data, or search text.

## Failure code policy
Codes are fixed enums: asset-missing, decompress-error, parse-error, convert-error, poi-error, addresses-error, tiles-error, storage-error, aborted, incomplete-at-phase, or unknown. The phase remains one of fetch/decompress/parse/convert/poi/addresses/tiles. `incomplete-at-phase` means a prior attempt did not record a completion; it does **not** prove memory exhaustion or Safari termination cause.

## Scope
Only built-package `js/app.js`, `js/maplibre-adapter.js`, and `js/stage-diagnostics.js` are changed. No JSON.gz/CSR graph, route engine, GPS raw data, IndexedDB layout/content, Service Worker, saved data or user content is changed. The builder remains derived/test-only and its deploy guard must reject it.

## Validation
Python verifies patch anchors, fixed enum/no-message handling, idempotency and byte-level scope. Node VM verifies marker pending/OK/NG/off-screen/no-fix states and rejects arbitrary failure text or non-integer phase duration. CI is not physical Safari evidence.

## Physical validation
Confirm diagnostics show `確認待ち` while MapLibre has not completed its render probe, then move to OK after a successful render query. Confirm marker rendering remains stable during interpolation. After reproducing a Safe Mode failure, collect diagnostics and compare BUILD_ID, phase, failure code, phase age and failure count. Do not delete saved data.
