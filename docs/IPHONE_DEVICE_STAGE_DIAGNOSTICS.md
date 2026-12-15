# iPhone Safari stage diagnostics contract

## 1. Scope and evidence

This is a documentation-only measurement contract for the exact packaged PWA source. It does not add runtime instrumentation or change startup order, graph formats, routing, storage, cache policy, or map rendering. The source call sites below were inspected in the packaged js/ files produced by the offline PWA source-review build.

All measurements must use a monotonic clock (performance.now()). A diagnostic failure must be best-effort and must never reject or delay a navigation operation. Do not add a second full-size copy of a regional payload merely to measure it.

## 2. Inspected call-site mapping

| Stage | Existing call site | What a future timer can measure | Limitation / safe label |
|---|---|---|---|
| IndexedDB routing Blob ready | js/app.js, loadOfflineRegion(); js/data-manager.js, getAsset() | Time around await NaviDataManager.getAsset(region, region + "-routing") | This includes DB open, manifest lookup, and asset lookup. Do not label it as a Blob-read-only duration. |
| Gzip decode / text ready | js/app.js, decodePackageJSON() | Time around the DecompressionStream("gzip") + Response(...).text() path | The gzip branch is selected only for the two recognized gzip MIME types. Blob.size is a compressed input size; JavaScript string .length is UTF-16 code units, not UTF-8 bytes. Do not allocate a second full string with TextEncoder just for telemetry. |
| JSON parse | js/app.js, the three JSON.parse(await decodePackageJSON(...)) call sites | Separate duration for routing, POI, and address payload parsing | Keep the three payload classes separate. Do not record any parsed names, addresses, coordinates, or route content. |
| Graph conversion | js/app.js, NaviOSMGraph.toGraph(raw, {consume:true}) | Time around graph conversion | This path deliberately consumes and nulls parsed node/edge input to reduce retention. Use existing build metadata for counts when present; do not enumerate millions of graph keys solely to create diagnostic counts. |
| POI/address data available | js/app.js, activePois / activeAddresses assignment after parse | Time until each parsed array is assigned | There is no eager "search index ready" event. js/osm-graph.js builds normalized per-record search data lazily in searchIndex() via a WeakMap, when searchName() is called. A first-search timer must be labeled as search execution/index warm-up, not startup index construction. |
| MapLibre style load | js/maplibre-adapter.js, init() awaits map.once("load") | Time until MapLibre emits load | load is not proof that a locally backed PMTiles tile has been rendered. The inspected source has no distinct first-local-tile-render callback. Leave that stage uninstrumented until a verified PMTiles-backed render boundary is added. |
| GPS map matching | js/app.js, handleGpsPosition() calls NaviOSMGraph.nearestSegments() for accepted fixes | Duration of the first accepted GPS matching call; later calls may be sampled separately | A route request also calls nearestSegments() for start and destination snaps in routeTo(). Keep live-position matching and route endpoint snapping as separate stage names. Never record the input position or snap coordinates. |
| Route calculation | js/app.js, routeTo() calls NaviNavigation.routeFromSnaps(); js/navigation.js delegates to NaviRouter.findPath() | Duration from entering routeFromSnaps() until it returns | Record success/failure and elapsed time only. Do not record destination text, path IDs, coordinates, edge IDs, or turn instructions. UI rendering and speech are separate work and must not be folded into route-computation time. |

If a future source revision changes these call sites, re-inspect the exact source and update this mapping before adding timers. When a boundary cannot be established without guessing, leave that stage uninstrumented.

## 3. Diagnostic record contract

Each record may contain only:
- a non-personal build identifier (commit SHA and CI run identifier);
- region key (for example, chiba);
- fixed stage name from the mapping above;
- elapsed milliseconds;
- payload byte counts only where already available without copying or decoding the full payload again;
- non-sensitive counts already exposed by build metadata or the existing result.

The inspected runtime does not currently expose a build SHA / CI run identifier to application code. Before emitting records, the packaging step must inject a static build-info value into the PWA. Do not invent a value from a URL, user data, or runtime state. Until that prerequisite exists, diagnostics must remain disabled or omit records rather than emit misleading identities.

Do not record GPS coordinates, headings, addresses, destination names, search queries, GPX content, route geometry, road identifiers, or precise timestamps that could reconstruct a trip. Do not add network telemetry. Persisting diagnostics, when later implemented, must be local-only, bounded, and best-effort.

## 4. Memory and validation interpretation

performance.memory, when available, is JavaScript-heap telemetry only. It is not WebKit process peak memory and does not represent all ArrayBuffer, Blob, GPU, renderer, or native allocations. navigator.storage.estimate() reports origin storage usage/quota, not RAM.

A release decision still requires real iPhone Safari measurements on the target device: cold start, regional data load, first map presentation, first route, and repeated offline relaunches. Record device model, iOS/Safari version, build identifier, stage durations, and externally observed process-memory high-water mark separately. Do not promote the experimental CSR path based only on synthetic benchmarks or JavaScript heap readings.
