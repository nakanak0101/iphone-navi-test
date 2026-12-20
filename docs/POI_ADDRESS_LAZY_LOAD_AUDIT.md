# POI / address lazy-load audit (design-only)

Date: 2026-12-20
Status: isolated design experiment; no production app patch in this branch.

## Current ownership and call path to verify
The packaged V1.6.1 app is inside `iphone_navi_v1_6.zip`, not as top-level `js/*.js` paths. The current integration pipeline applies patchers to this archive. Do not assume branch root JS files exist.

Audit exact package call sites before implementing:
- `loadOfflineRegion(region)` currently loads routing graph, POI and address assets before map boot.
- destination search calls `NaviOSMGraph.searchName(activePois.concat(activeAddresses), destination, 1)`.
- data manager reads installed region assets from IndexedDB.
- preserve search input order, promoted-field fallback and existing error behavior.

## Candidate contract
- Do not load or JSON.parse POI/address on map/routing startup.
- On explicit destination lookup, fetch the selected region/key from existing IndexedDB asset storage.
- One in-flight Promise per region/key; duplicate calls share it.
- Cache parsed array/index after successful validation.
- On failure clear pending Promise, show retryable error, preserve graph/map and previous region.
- Cold offline restore must work without network.
- Search awaits load before running same search function.
- If user selects another region during load, discard stale result or scope cache by region.
- preserve exact result ordering and all search behavior.

## Failure and concurrency
- simultaneous searches parse once;
- failed first fetch can succeed on second attempt;
- missing/corrupt JSON never marks key loaded;
- app can start map with POI/address unavailable;
- first search failure does not break route graph;
- rapid duplicate destination requests do not duplicate storage reads;
- region switch while loading cannot populate the new region cache with old data.

## Expected benefits and limitations
Likely lowers startup retained memory and startup parse pressure. It does not remove the first-search parse peak or routing graph conversion peak. First search latency increases. It is not a remedy for a crash that occurs while downloading or expanding the routing graph unless instrumentation shows POI/address overlap is a contributor.

## Data and compatibility gates
- schemaVersion 3 JSON.gz remains canonical.
- No road filter, CSR default, MapLibre/PMTiles change, or IndexedDB schema migration.
- POI tags slimming in PR #48 stays separate until full Chiba build and consumer audit pass.
- Before/after exact ordered results for `千葉駅`, `幕張メッセ`, `らーめん`, `260-0026`.
- Full canonical route fixtures still required for route semantics if any graph runtime code changes.
- physical iPhone Safari metrics marked unmeasured until captured.

## Decision
Build a separate lazy-loader candidate only after extracting the exact pinned archive, tracing every `activePois` / `activeAddresses` caller including demo-start, route button, route-to, region-switch and Safe Mode. Never introduce asynchronous loading under an unawaited caller.
