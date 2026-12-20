# iPhone Safari memory: low-risk implementation audit and device validation plan

Date: 2026-12-20

Status: documentation-only proposal. No production loader, graph, routing payload, schemaVersion 3, PMTiles reader, cache policy, or deployment behavior is changed by this document.

## Executive decision

Preserve the current V1.6.1-derived runtime and schemaVersion 3 `chiba-routing.json.gz` as the authoritative route source. Do not switch the default to NAVICSR1, do not split the regional graph, and do not replace the loader with a streaming parser as the first step.

**Terminology correction:** CSR in this project means *Compressed Sparse Row*, a compact graph representation using JavaScript TypedArrays. It does not mean Client-Side Routing or C++ implementation. CSR/NAVICSR1 remains a valid isolated experiment and default-off; this plan does not reject it.

The safest path is:
1. Reuse existing local-only stage diagnostics and map-only Safe Mode candidates (PR #17 and the related PR #16 line); do not duplicate them.
2. Establish a physical-iPhone baseline for the actual package and separately observe JavaScript heap, page/WebContent process memory where available, and device-level termination/relaunch behavior.
3. Audit startup ownership/lifetime of routing JSON, graph, POI/address payloads, PMTiles readers and caches. Apply only reversible, one-variable-at-a-time lifetime/order changes after proving the relevant data is not needed earlier.
4. Keep graph conversion's `consume:true` opt-in as a separately measured candidate. PR #39 measures post-GC retained heap on a synthetic host graph, not conversion peak or Safari RAM.
5. Explore streaming JSON tokenization only as a parser experiment. Existing host evidence shows that building the current object-per-node graph dominates memory even after avoiding the full JSON text string.
6. Consider a new compact representation only after the above establishes what portion of the high-water mark remains dominant.

No merge, Pages deployment, Firebase deployment, or production switch is authorized by this study.

## Map and terminology boundary

The map renderer is MapLibre with PMTiles, not Leaflet. References in the external report to Leaflet are not applicable to this repository. Terms such as “POI closed loop” or “PA/SA closed loop” have no established meaning in the reviewed project docs; do not use them as evidence without a precise definition. A closed OSM way, facility polygon, routing cycle and drivable access road are distinct.

## Repository-specific evidence

### Current payload and loader boundary

The documented V1.6.1-derived path is:

`Fetch/Blob → DecompressionStream("gzip") → Response(...).text() → JSON.parse() → NaviOSMGraph.toGraph()`

Recent verified Chiba builds have routing gzip near 77.4 MB, with expanded JSON measurements near 938 MB in earlier verified runs. Expanded file size is not JavaScript heap size and must not be converted into a RAM estimate using an assumed multiplier.

POI and address are separate payloads. Existing docs record approximately 29.4 MB expanded POI and 2.9 MB expanded address payloads for an earlier verified run. Load-order changes can reduce overlap, but do not assume these data are unused until the current call graph and search/navigation UI dependencies are checked.

PMTiles is a separate map archive. The current chunked storage candidate works with 4 MiB verified chunks and a range-backed reader. This does not bound total WebKit memory to 4 MiB: browser/network buffers, range buffers, IndexedDB transaction buffers, decoder allocations, renderer/GPU memory and other caches remain separate contributors.

### Existing stage diagnostics and Safe Mode

PR #17 already adds local-only timing around asset lookup, gzip/text decode, JSON.parse, graph conversion, POI/address decode+parse, initial/cached search, nearest-segment work and route search. It also labels `performance.memory` as JS heap only, not total WebKit process RAM. A graph-boot marker and map-only Safe Mode prevent automatic graph reload after an interrupted boot and require explicit retry.

That is the existing baseline to reuse. It is not necessary to create a second instrumentation subsystem. The related PR #16 is cumulative and includes additional inherited candidates; do not treat its aggregate diff as Step-1-only.

### PR #39: what its result does and does not show

PR #39 is Draft/open/unmerged. It uses the V1.6.1 source archive and a synthetic schemaVersion 3 graph of 100,000 nodes and 199,998 directed edges, seven alternating Node v24.22.3/Linux samples.

Reported median post-GC retained heap:
- normal conversion: 134,000,168 B
- consuming conversion: 107,669,272 B
- difference: 26,330,896 B

Median conversion times were 458.66 ms vs 456.17 ms. After allocating synthetic POI/address fixtures and releasing both source inputs, the reported retained-heap medians differed by only 224 B.

Interpretation: the test demonstrates earlier release of raw input in a graph-only checkpoint. It is not a controlled peak-memory comparison; it does not measure peak heap during conversion, process RSS, WebKit native/GPU memory, or iPhone Safari RAM. It is useful evidence for object-lifetime semantics, not proof that consume mode solves the full Chiba startup memory problem.

### Existing host streaming experiment

The architecture study records a streaming tokenizer reading a real earlier Chiba gzip payload and recovering 1,941,701 node records, 4,166,791 directed edge records and 587 restriction records without constructing the full JSON string. Parser-only host measurement was about 18.32 seconds, terminal Node heap ~15.4 MB and RSS ~151 MB.

A separate attempt then fed all nodes into the existing object-based graph builder. Host RSS was about 1.04 GB after nodes and per-node adjacency/spatial structures, before all edge records were added; at 500,000 edges RSS was about 1.17 GB and the run was stopped. Therefore, avoiding the full JSON string alone does not eliminate the cost of the current graph representation. These are host-side measurements, not iPhone measurements.

## Corrections to overly strong claims in the attached Safari/iOS memo

- The reported ~100 MB iPhone SE (3rd generation) and ~200 MB iPad (8th generation) crash points are observations from one third-party test under one iOS 26.2/device condition. They are not universal WebKit limits, API guarantees, or safe budgets for this app.
- There is no single stable per-page JavaScript heap limit that can safely be assumed across iPhone models, OS builds, tabs, foreground/background state and memory pressure.
- `JSON.parse` requires source text and parsed result to overlap in lifetime during parsing, but “always at least 2× expanded JSON” is not a measured general law. String representation, token shape, object/array layout, GC timing and parser internals vary. Measure the app on device.
- `DecompressionStream` being streaming does not make a subsequent `Response.text()` + `JSON.parse()` pipeline memory-streaming. The entire decoded text is still materialized for parse.
- Explicitly assigning a reference to `null` only helps if no other references retain the object. It makes the object collectible; it does not guarantee immediate collection or lower the observed process high-water mark.
- `performance.memory` (where exposed) is JS heap telemetry, not total WebKit process memory. A device-level memory/termination observation is still needed.
- A target such as 80 MB or 100 MB should not be used as a hard acceptance threshold without device-specific measurements and a defined accounting method.

## Ranked low-disruption options

| Order | Candidate | Expected leverage | Risk | Decision |
|---|---|---|---|---|
| 1 | Reuse existing stage diagnostics and record physical-device baseline | Very high information value; no runtime memory claim needed | Low | Do first |
| 2 | Audit and shorten overlap between JSON text, parsed raw payload and graph conversion | Potentially high at graph-build transition | Low–medium | Inspect exact references before changing |
| 3 | Prove POI/address are not needed for graph activation, then defer until search/address UI is used | Small–medium; depends on payload retention and startup overlap | Medium due to UI/search behavior | Candidate after dependency audit |
| 4 | Keep map layers, marker batches, route overlays and optional visual features lazy until needed | Usually secondary to graph; can reduce cold-start overlap | Low–medium | Audit, then isolate |
| 5 | Tune one cache at a time (PMTiles 4 MiB chunk policy, map/render caches) | Small–medium, workload-dependent | Medium: more reads, latency or stale data | Measure current cache first; do not blindly halve |
| 6 | Use `toGraph(raw,{consume:true})` in a separate candidate | PR #39 suggests earlier raw-input release at graph-only checkpoint | Medium: caller ownership / error-path / shared-reference risks | Keep opt-in; verify exact Chiba semantics and peak |
| 7 | Streaming tokenizer feeding the existing object graph | Saves full JSON text allocation but not dominant graph allocations | Medium–high | Parser-only benchmark exists; don't treat as end-state |
| 8 | Partial TypedArray replacement for a sharply bounded structure | Potentially meaningful if that structure is a proven hotspot | Medium–high | Only after profile identifies target |
| 9 | Full CSR / chunked graph / schema migration | Potentially largest structural change | High | Keep experimental/default-off |

Important nuance: lazy POI/address loading cannot remove memory if the app immediately loads those datasets before first navigation or if search/index code has hidden eager dependencies. Confirm with code-level call graph and stage timings. Reducing PMTiles chunk size is a cache/buffering experiment, not a guaranteed one-for-one reduction in total process RAM.

## Incremental experiment plan

### Phase A — establish actual baseline (no runtime modification)

Use the latest verified Chiba package and a physical device. Record:
- exact iPhone model, iOS version and Safari build;
- installed package build SHA, workflow run ID and routing gzip SHA-256;
- cold/warm startup, whether data is already in IndexedDB, available device storage and foreground/background state;
- stage durations already exposed by existing diagnostics;
- whether Web Inspector shows JS heap growth and whether Safari/WebContent process survives;
- device-observed peak or memory-pressure evidence if available from a repeatable system/tooling path.

Run at least three cold-start and three warm-start attempts per device. Record medians and maxima. Do not log search strings, addresses, GPS coordinates, headings, destinations, GPX, route geometry or edge IDs.

### Phase B — source ownership audit (no behavior change)

Map exact lifetimes of compressed response Blob/ArrayBuffer, decompressed stream chunks and decoded text, parsed raw nodes/edges/restrictions/metadata, graph node/adjacency/spatial structures, POI/address source objects and search-index cache, PMTiles reader, chunk buffers, tile/render caches and map layers.

For each stage, identify variables and closures that still reference earlier-stage objects. Confirm whether graph conversion is synchronous and where locals are scoped. Record every `await` boundary because it can extend object lifetime.

### Phase C — one low-risk candidate per branch

1. **Reference-lifetime candidate:** only restructure local scopes or clear a proven-unneeded reference after conversion succeeds. Preserve default conversion API and error recovery. Add tests that keep route results, turn restrictions, nearestSegments and search behavior unchanged. This cannot reduce peak before conversion completes; its expected gain is post-conversion overlap only.
2. **POI/address lazy-load candidate:** preserve asset names, checksums, schema and current search behavior. Load only when the search/address surface needs the dataset. Test first-search latency, retries, offline behavior, duplicate loads, concurrent requests, Japanese normalization, aliases and result ordering. Do not change route graph load or route semantics.
3. **Map/cache candidate:** defer optional overlays and cap the identified cache via an explicit option. Keep PMTiles range-reader behavior intact. Compare repeated pan/zoom and route overlay rendering for request count and latency.

Each candidate must be independently switchable, have a rollback path, and leave the previous package usable. Do not stack multiple optimizations before separate measurements are complete.

### Phase D — parser proof-of-concept only

Build an isolated parser comparison using the exact schemaVersion 3 payload and same record counts/hashes. Verify every node, directed edge, restriction, metadata field and numeric precision. First prove the tokenizer outputs exactly equivalent records; then evaluate feeding the current builder. Because current object-graph construction is a known host memory hotspot, this phase is exploratory and should not be called the solution to iPhone memory until the target graph representation also changes and passes device testing.

### Phase E — later representation experiments

If device profile still shows graph construction as dominant, evaluate one bounded TypedArray replacement (not a wholesale graph rewrite) and compare with the existing route engine. Full CSR or spatially chunked graph remains separately versioned. Preserve directional connectivity, restrictions including via-way/conditional cases, access/barriers, bridge/tunnel/layer, vehicle profile, names, geometry and GPS map matching. No production switch until differential tests and device gates pass.

## Acceptance criteria

A candidate advances only if all apply:
- Existing JS regression tests, address-search regression, package integrity and relevant contract suites pass unchanged.
- All 90 directed IC/JCT OD cases and 181 rural POI reachability cases (or canonical source fixtures if restored) show no unexplained regression; do not use guessed fixtures.
- SchemaVersion 3 payload bytes and parser semantics remain unchanged for loader/lifetime-only candidates.
- No app restart loop; interrupted load returns to map-only Safe Mode; explicit retry remains available.
- Cold and warm startup complete repeatedly on target iPhone without Safari/WebContent termination, blank map, missing route, failed search or corrupted offline data.
- Stage durations and available memory observations improve or remain within a pre-registered tolerance; report distributions, not a single best run.
- If total process-memory high-water mark cannot be measured, explicitly state unknown rather than substituting JS heap, file size, Node RSS or build-runner RSS.
- No “80 MB safe limit” or “100 MB Safari limit” without device-specific measurement methodology.

## Immediate next actions

1. Reuse PR #17's stage diagnostics and Safe Mode as candidate baseline; verify its latest CI and branch status before layering changes.
2. Keep PR #39 Draft and unmerged; append only clarified interpretation if documentation needs it.
3. Reuse PR #30 and the architecture study as evidence; do not duplicate the design.
4. Create one new Draft PR containing this audit/experiment plan only, based on the existing memory/storage audit branch.
5. In parallel, identify a current iPhone test device and prepare exact latest package + Web Inspector steps. Device testing remains pending until physical-device evidence is supplied.


## iOS compatibility correction

The gzip `DecompressionStream` path is targeted at iOS 16.4 or later. This is an API-level candidate minimum, not verified whole-app support. MapLibre, PMTiles, IndexedDB, Service Worker, offline relaunch and large-graph behavior still require device testing. Runtime feature detection remains authoritative; do not rely only on User-Agent. See `INTEGRATION_README.md` and `docs/DEVICE_MEASUREMENT.md`.


## Run #158 loader dependency audit (2026-12-20)

This is a static source audit of the exact Run #158 package archive, not a runtime measurement or a proposed production change.

### Observed ownership and call graph

- In `js/app.js`, `loadOfflineRegion(region)` first retrieves and parses the routing asset and converts it to the graph. It then eagerly retrieves, decompresses and parses `region+"-poi"` into `activePois`, followed by `region+"-addresses"` into `activeAddresses`. MapLibre/PMTiles initialization occurs after those steps.
- Within the reviewed `js/app.js`, the only direct use of `activePois` and `activeAddresses` is the destination lookup in `routeTo(destination)`: `NaviOSMGraph.searchName(activePois.concat(activeAddresses), destination, 1)`. They are not used by graph conversion, nearest-road snapping, route expansion or MapLibre tile initialization in this file.
- `routeTo` is currently synchronous and has multiple callers: the route button, the demo-start path, and the no-installed-region startup path. A lazy-load candidate must update and test all these call paths deliberately; changing only the button handler would be incomplete.
- `js/data-manager.js` already exposes `getAsset(region,key)`, which resolves the current installed manifest in IndexedDB and returns the stored Blob for an asset key. A search-triggered loader can reuse the existing local asset API and existing asset names; a new download/catalog/storage mechanism is not required by this source audit.
- `js/osm-graph.js`'s `field(record,key)` reads promoted top-level fields first and falls back to `record.tags`. `searchIndex` memoizes by record in a `WeakMap`; the audit found no other direct application-level consumer of the loaded POI/address arrays in `js/app.js`.

### Low-risk candidate and limits

The first lazy-load experiment should defer POI/address Blob decode and JSON.parse until the first explicit destination search, while preserving the exact existing search input order and `searchName(activePois.concat(activeAddresses), destination, 1)` semantics. It must have a single-flight guard so rapid repeated route-button/demo requests do not start duplicate decodes; failures must leave graph/map state usable and allow a later retry. Keep the package asset keys, catalog, schemaVersion 3 routing asset and offline IndexedDB storage unchanged.

This can reduce work and retained POI/address objects during initial graph activation when the user does not search immediately. It **does not eliminate the POI/address parse peak when the first search occurs**, and it does not reduce the routing graph's own conversion peak. The POI slimming candidate in PR #48 should be validated against a full package build before combining it with lazy loading. Releasing search arrays after a successful lookup may further reduce retained memory, but should be a separate measurable change because repeat-search latency and target-record ownership need explicit tests.

### Required regression gates before implementation

- Compare the exact ordered result IDs for the existing four representative queries and all promoted POI fields before/after lazy loading.
- Preserve address normalization, Japanese aliases, postcode matching and POI-before-address tie ordering.
- Test search after cold offline restore, after manual Safe Mode retry, first search after reload, repeated searches, rapid duplicate requests, missing asset, corrupt gzip/JSON, and a retry after a transient failure.
- Verify route-button and demo-start callers await or safely handle the asynchronous search operation; the no-installed-region demo graph path must retain current behavior.
- Record first-search latency separately from startup duration and post-search retained heap. iPhone Safari/WebKit values remain unmeasured until physical-device testing.
- Keep this as a separate Draft branch/PR after PR #48's full Chiba package validation; do not stack it into the official base.
