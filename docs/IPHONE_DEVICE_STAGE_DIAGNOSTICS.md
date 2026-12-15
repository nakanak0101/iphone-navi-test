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

## 5. Verified implementation boundary (2026-12-15)

This section separates production behavior from independent contract simulations. Passing a contract test is not evidence that the corresponding feature is integrated into the PWA.

| Area | Verified in source / CI | Not yet proven |
|---|---|---|
| Offline map | The production adapter creates a `File` from the locally stored PMTiles Blob, uses `pmtiles.FileSource`, registers the `pmtiles` protocol, and points the MapLibre vector source at that protocol. A separate local-source test reads a non-empty Chiba MVT tile through `FileSource` and `Protocol`, and compares those bytes with direct archive access. | The protocol test does not instantiate MapLibre in a browser or prove that WebGL rendered pixels. The current source still treats MapLibre `load` as readiness; that event alone is not proof of first local tile render. The latest PR #2 Chiba package must complete before the PR #6 CI can run this check against the exact current build. The earlier archive used for local verification is a prior build, not the latest package. |
| Startup memory | The production source opts into `NaviOSMGraph.toGraph(raw, {consume:true})`, releases raw node/edge references during conversion, and avoids some temporary collections in spatial-index construction. CI's synthetic 100,000-node / 199,998-directed-edge benchmark measured 133,982,080 bytes after graph conversion in non-consuming mode and 107,660,336 bytes in consuming mode: 26,321,744 bytes (19.65%) lower retained Node.js heap at that checkpoint. | This is a synthetic Node.js heap result, not iPhone Safari process-memory evidence. The routing payload still passes through gzip decompression to a large text string and `JSON.parse`; the benchmark does not measure that full startup peak. The CSR binary path remains experimental and must not replace the production graph until routing, snapping, turn restrictions, route geometry/instructions, and real-device memory are all covered. |
| Heading-up | The production `js/camera.js` uses circular-angle normalization, shortest-angle smoothing, and a 1.5 m/s GPS-course reliability threshold. A production-source test now loads that actual file and checks wrap-around, smoothing, threshold, invalid inputs, and 2D/3D pitch. | The current heading source is geolocation course (`coords.heading`), not a calibrated device-compass/DeviceOrientation path. The test validates helper logic, not magnetic heading accuracy, sensor permission behavior, or moving-vehicle response on an iPhone. |
| Routing | CI compares A* against an independent turn-state Dijkstra reference across 500 randomized queries with synthetic `no` / `only` restrictions. Separate experimental CSR tests compare typed-array routing with Map/Set reference results on deterministic graphs. | These are synthetic graphs. The V1.6.3 vehicle-dimension and via-way restriction tests are specification contracts, not the production parser/router. Real Chiba route differential testing against the current package is still required; do not label full restriction parity as complete. |
| GPS track / GPX | The repository has lifecycle, track-storage, and GPX 1.1 contract tests. They validate sequence continuity, transaction rollback in an in-memory store model, segment gaps, and GPX parsing/export rules. | The inspected production PWA files do not yet contain a track recorder, durable track IndexedDB store, track UI, or GPX export integration. These contract tests are not a browser IndexedDB test and do not mean users can record/export a trip in the current PWA. |

### CI interpretation

The runtime validation run may pass while the live Chiba payload check is explicitly skipped with a warning because no successful build exists for the exact current PR #2 HEAD. In that case, report the static/runtime contracts as passed and the real-data payload check as pending; do not convert a skipped prerequisite into a pass.

For the local PMTiles test, the acceptance chain is:
1. A successful Chiba build for the exact current PR #2 HEAD exists.
2. Its `iphone-navi-chiba-offline-package` artifact is downloaded and CRC-checked.
3. The PMTiles `FileSource` reads a non-empty tile from the packaged archive.
4. The PMTiles Protocol returns identical tile bytes.
5. A separate browser/device validation confirms MapLibre actually renders the local tiles offline.

Only steps 1–4 are covered by the current package-level test. Step 5 requires a browser/device rendering check, with iPhone Safari still the final target.

## 6. Latest Chiba package evidence (2026-12-15, Run #49440269900)

Exact source commit: `b8e5e861f0e76a29ddd1d7587d93ecd2dbabf548`.

- Chiba offline package artifact: 188,157,940 bytes (ZIP); 1,113 entries; ZIP CRC validation passed.
- Chiba PMTiles archive: 98,983,255 bytes. The package-level Node test loaded the packaged `vendor/pmtiles.js`, opened the archive through `FileSource`, and successfully compared Protocol bytes against direct archive reads for all 9 tiles in a 3×3 neighborhood at zoom 12 around the archive center. All 9 tiles were non-empty; the center tile was 76,538 bytes. This validates the archive and PMTiles Protocol path, not MapLibre/WebGL rendering.
- Vector tile metadata reports 9 vector layers; archive center is approximately longitude 140.3107247, latitude 35.5017401.
- Routing payload: 77,303,759 compressed bytes and 937,580,555 decompressed bytes (12.129× expansion). The build report verifies gzip integrity/size, but this is not an iPhone memory test.
- Graph inventory: 1,944,862 nodes, 4,173,048 directed edges, 90,688 POIs.
- Builder peak RSS: 6,750,768 KiB; elapsed wall time: 50 minutes 7.58 seconds. These are GitHub runner build metrics, not Safari runtime memory.

### Routing restriction caveats in this exact build

The build report found 6,939 restriction relations: 609 compiled, 1,788 unsupported, and 4,523 outside the graph. It also reports 21,330 unsupported access ways skipped and 126 unsupported one-way ways skipped. Warnings include via-way and conditional turn restrictions, same-way non-U-turn restrictions, vehicle-specific dimension/weight limits, conditional access, and conditional one-way handling. Therefore the Chiba routing graph is generated successfully, but full real-world restriction parity is not established.

The separate experimental CSR artifact is 39,790,014 bytes as a ZIP containing a 98,462,501-byte binary. Its metadata reports 597 compiled turn rows and 12 skipped source turn relations (4 missing from-way, 8 missing to-way). It omits road names, route geometry, GPS spatial index, via-way/conditional restrictions, and vehicle dimensions/weight limits. It remains experimental and is not wired into production startup.

These figures must be refreshed from the matching artifact whenever PR #2 produces a new Chiba package. Do not reuse them as facts about a later build.
