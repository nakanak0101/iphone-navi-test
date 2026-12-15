# V1.6.4 iPhone Memory Architecture Study

Status: design study only; no production implementation is claimed.

Date: 2026-12-06

## 1. Evidence from the verified Chiba build

Run #16 completed successfully and the downloaded artifact matched the GitHub artifact SHA-256. The real Chiba routing payload contains:

- 1,941,701 nodes
- 4,166,791 directed edges
- 77,179,583 compressed bytes
- 936,157,774 decompressed JSON bytes (measured by streaming gzip decompression)
- POI JSON: 29,372,875 decompressed bytes
- Address JSON: 2,863,660 decompressed bytes

The current startup flow reads the complete routing Blob, calls gzip decompression to a full text string, calls JSON.parse, and then calls `NaviOSMGraph.toGraph`. That conversion constructs per-node objects, adjacency arrays, spatial index arrays, per-edge objects, and segment index arrays. Several large representations may coexist during startup. Actual peak iOS WebKit memory has not yet been measured.

## 2. Keep these layers separate

### Map rendering
Keep PMTiles as the map container. The existing local FileSource/PMTiles reader can obtain tile data on demand from a stored local Blob. Do not convert the PMTiles archive into a large JSON object or copy it into Cache Storage. Validate actual local range-read behavior on iPhone Safari.

### Offline persistence
The user may download the complete Chiba region once and keep it locally. "Stored on device" must not mean "decompressed into the JavaScript heap". IndexedDB is the durable region-data store; Cache Storage is reserved for the app shell and static runtime assets.

### Runtime memory
Only the current view, nearby map-match/search data, route corridor and a bounded forward look-ahead should be expanded into detailed in-memory objects. Keep an explicit byte/count budget and pin current-route chunks while routing.

## 3. Candidate routing architecture

A single local-only chunk approach is insufficient for long-distance routing: a destination can be many chunks away, and a local graph cannot know the full connectivity. Evaluate a two-level architecture:

1. **Compact regional routing index** — compact, typed-array or binary data for statewide connectivity and coarse route planning. Avoid JS object-per-node/edge expansion. Keep enough stable IDs, directional connectivity and cost metadata to identify a plausible corridor.
2. **Detailed spatial chunks** — independently compressed graph chunks keyed by a fixed grid or spatial hierarchy. Each contains detailed nodes/edges needed for map matching, turn guidance and exact route validation. Load the current area, origin/destination cells and the coarse route corridor; expand the corridor when a compliant route is not found.
3. **Bounded cache** — LRU for unpinned detailed chunks. Pin current position, active route and a speed/heading-dependent forward look-ahead. Eviction must never discard route state still in use.
4. **Exact route validation** — the detailed graph remains authoritative for turn restrictions, one-way roads, barriers, access tags and bridge/tunnel/layer separation. A coarse route is only a loading hint; it must not be presented as a legally drivable final route.

Alternative to compare: a compact full-region CSR graph (node coordinate arrays, edge offset arrays, target arrays and compact edge attributes) kept resident, with only geometry/spatial segments loaded locally. Benchmark this against hierarchical corridor loading before selecting a final architecture. A typed-array graph may be simpler for cross-region A* but still consumes a nontrivial fixed memory budget.

## 4. Chunk boundary invariants

- Stable OSM node, way and directed-edge identity across all chunks.
- Directed edges are not duplicated or dropped when crossing chunk boundaries.
- Boundary nodes have explicit cross-chunk continuation records.
- Turn restrictions retain incoming/outgoing edge identity and active relation-sequence state across chunk boundaries.
- Barrier, access, oneway, bridge, tunnel, layer, toll, speed and road-class attributes survive serialization.
- No unknown or unloaded chunk may be silently treated as unrestricted.
- Very long edges spanning several cells must be indexed without gaps.
- POI/address source coordinates stay independent of routing-only graph splits.

## 5. POI and address lookup

Do not load all 90,540 POIs and every address object into memory at app startup. Build a small local lookup directory (normalized name/alias/postcode prefix plus chunk key), and load bounded result chunks on demand. Preserve existing Japanese normalization, aliases/readings, postcode matching, scoring and result ranking with regression fixtures.

## 6. Download and cache behavior

- Show total package size and a storage estimate before download; treat quota as an estimate, not a guaranteed reservation.
- Keep old package generation active until the new generation is fully verified and its manifest is atomically switched.
- Prefer chunk-addressable assets that can be saved and verified independently.
- Avoid retaining a complete large stream in a chunks array and then creating another full-size ArrayBuffer solely for SHA-256. Evaluate streaming SHA-256 or per-chunk hashes without weakening integrity checks.
- Service Worker must bypass Cache Storage for region payload and mutable catalog. On activation remove previously duplicated region/catalog entries from the app-owned cache, but preserve static shell assets.

## 7. Required benchmark and tests before release

### Build-time
- Report compressed/decompressed bytes per data family.
- Measure elapsed time and peak RSS for PBF extraction, graph construction, serialization and package assembly.
- Produce deterministic output and compare graph counts/IDs before and after any chunk builder.
- Add a stress fixture with long edges, high-degree junctions, disconnected components, barriers, one-way roads, and restrictions crossing chunk boundaries.

### Runtime
- Track loading/decompression/parse/graph-build timings separately.
- On actual iPhone Safari, measure or infer peak memory and record OS process termination.
- Exercise a short local route, a cross-prefecture route, a route crossing multiple chunks, detour, reroute and no-route.
- Verify all needed route chunks are loaded before exact routing; explicitly expand corridor on a miss.
- Verify LRU byte limit and active-route pinning.
- Force quit/relaunch, reboot, airplane mode, storage pressure and interrupted downloads.
- Run the full legacy JavaScript/search/barrier test suite unchanged.

## 8. Decision gates

Do not replace the production graph format until:
1. At least two candidate representations have measured size and processing costs.
2. The chosen format can preserve routing semantics at chunk boundaries.
3. The full Chiba build can be deterministically regenerated and compared.
4. Synthetic long-range/cross-chunk route tests pass.
5. Real iPhone Safari testing confirms startup and rerouting stay stable.

This document is an architecture plan, not a claim that chunked routing or an iPhone-safe memory budget has already been implemented.


## 9. Initial memory-reduction patch and synthetic measurement

An opt-in conversion path has been prepared for the V1.6.1 graph representation:
- Existing callers retain the original non-destructive `NaviOSMGraph.toGraph(raw)` behavior.
- The offline startup path uses `toGraph(raw,{consume:true})`.
- Conversion iterates node properties without constructing the large `Object.entries(raw.nodes)` array, releases the source node dictionary before edge conversion, nulls each consumed raw edge, and releases the source edge array after conversion.
- The max-speed scan now iterates adjacency keys directly instead of creating a full temporary `Object.values(adjacency)` array.
- The app drops its top-level raw JSON reference immediately after conversion, before parsing the POI and address datasets.

Local Node.js synthetic benchmark, 100,000 nodes / 199,998 directed edges, with 90,540 POIs and 20,000 address fixtures allocated after graph conversion:
- Baseline heap after graph conversion while raw input remains: 133,413,344 bytes.
- Consuming conversion heap at the same stage: 107,090,784 bytes.
- Difference: 26,322,560 bytes (19.73% lower at that checkpoint).
- This is a single host-side synthetic measurement, not iPhone Safari memory evidence. It does not remove the full gzip decompression or `JSON.parse()` of the 936,157,774-byte routing JSON. It does not establish that the whole Chiba graph fits in iPhone memory.

## 10. Download storage preflight

A conservative client-side preflight checks `navigator.storage.estimate()` after reading the package manifest and before fetching regional payload bytes:
- If the browser supplies a finite quota/usage estimate and free space is below the package's declared total bytes, the download is stopped before any regional file fetch.
- If the estimate is unavailable or throws, the UI warns but does not block the download.
- A 15% headroom threshold is displayed as a warning only; it is not treated as a guaranteed reservation.
- Existing installed package generation continues to be retained until the new manifest is fully committed.

This check is best-effort because the estimate can change and does not reserve storage. It is not a substitute for atomic IndexedDB writes, quota-exceeded rollback tests, and real-device Safari validation.


## 11. Spatial segment index allocation optimization (prepared; pending CI)
The graph memory patch now uses two direct-indexing paths:
- When the bounding rectangle spans at most 64 spatial cells, nested x/y loops construct each unique cell key and append the segment directly. This avoids both the temporary `cells` array and a per-edge `Set`.
- For longer segments sampled at half-cell intervals, neighboring 3×3 samples can overlap. That path keeps only a `seenCells` Set for the current segment and indexes each cell as it is discovered; it does not build a separate sampled-cell array.
- Runtime regression fixtures cover short segments, long sampled segments, and GPS `nearestSegments()` matching on both.
This is an allocation-reduction hypothesis based on the source's branch invariants. The corrected patcher and tests are prepared on the feature branch; the effect on build time and memory still needs CI validation against the previous implementation.


## 12. Compact full-region CSR as an alternative to a large route-corridor hierarchy

For the verified Chiba counts (1,941,701 nodes and 4,166,791 directed edges), a compact Compressed Sparse Row (CSR) graph is worth benchmarking alongside the hierarchical route-corridor design. CSR stores each node's outgoing edges in one contiguous range; the start of the range is in `offsets[node]`, and the edge targets are in one flat array.

Illustrative fixed-width array sizes (decimal bytes, before compression, metadata, strings and spatial lookup):
| Array | Type | Approximate bytes |
|---|---|---:|
| longitude + latitude | 2 × Int32 scaled coordinates (e.g. E7) per node | 15,533,608 |
| adjacency offsets | Uint32 per node + terminal offset | 7,766,808 |
| edge target node | Uint32 per directed edge | 16,667,164 |
| edge length/cost | Float32 per directed edge | 16,667,164 |
| speed | Float32 per directed edge | 16,667,164 |
| routing flags | Uint16 per directed edge | 8,333,582 |
| way reference (optional) | Uint32 per directed edge | 16,667,164 |

Core subtotal without the optional per-edge way reference: 69,135,117 bytes (~65.9 MiB). With the optional way reference: 85,802,281 bytes (~81.8 MiB). These are arithmetic estimates for the listed arrays, not a complete graph size, not measured output, and not a promise that Safari can safely keep that amount resident.

Potential runtime benefits:
- Typed arrays avoid millions of separately allocated node/edge/segment objects.
- A* can traverse contiguous edge ranges with numeric node IDs.
- Signed Int32 E7 coordinates preserve sub-meter coordinate precision without using Float64 coordinate arrays.
- Restriction references can be translated at build time into directed edge indices and sparse transition tables rather than runtime string comparisons.
- The OSM node-ID-to-dense-index mapping can be build-time only if the application uses dense IDs internally and POI/route snapping resolves directly to the same compact node/edge indices.

Important missing costs and constraints:
- Turn-restriction state, including via-way automata and conditional/vehicle-profile rules, needs its own sparse representation; this cannot be omitted or weakened.
- POI/address lookup and edge names/highway attributes need string tables or separate regional chunks.
- GPS map matching needs a spatial index. Keep this separate and regionally chunked so the full geometry index is not required at startup.
- A* open-set, g-score, parent and visited-state arrays add further memory. Their actual high-water mark must be measured.
- If the CSR graph is too large to retain, keep a small statewide hierarchy/coarse graph and fetch exact detailed chunks along an expanded route corridor. The exact detailed graph remains authoritative.

Decision experiment:
1. Build both (a) JSON object graph, (b) compact CSR arrays, and (c) compact coarse graph + detailed spatial chunks from the same PBF.
2. Compare byte counts, gzip/zstd package size, build time, peak builder RSS, typed-array load time, A* time, map-match time and peak memory.
3. Verify exact equality of directed connectivity and route costs on fixtures; then verify one-way, barriers, layer/bridge/tunnel, vehicle limits, via-node/via-way turn restrictions and no-route behavior.
4. Use Safari on an actual iPhone to measure initial open, local route, cross-prefecture route, reroute and low-memory behavior before selecting a representation.

CSR is only an alternative to measure. It is not implemented or production-validated by this document.


## 13. Browser storage persistence visibility and user-triggered request

The actual baseline calls `NaviStorage.persist()` at application startup and only reports a message when the request succeeds. A denied or unsupported request is silent, so a user can download a large region without knowing that browser-managed best-effort storage may be evicted under storage pressure.

The prepared patch:
- Exposes `NaviStorage.persisted()` to report current persistent status (true / false / unavailable).
- Exposes `NaviStorage.requestPersistence()` with explicit `supported`, `granted`, and `persisted` results.
- Calls `requestPersistence()` from the user's regional download action, rather than silently at app startup.
- Shows the current status in the settings storage panel and reports the outcome before download begins.
- If persistence is denied or unavailable, warns that saved data may be removed; the download still proceeds.
- Keeps legacy `persist()` boolean behavior for existing callers.

This is a visibility and best-effort persistence improvement only. The user agent retains the decision, and a successful persistent-storage request is not an unconditional guarantee against all data loss, device resets, user-cleared website data, browser defects, or explicit deletion. IndexedDB integrity checks, atomic version switching, quota failure rollback and actual iPhone Safari force-quit/reboot/airplane-mode tests remain required.


### Spatial-index equivalence regression
A deterministic JavaScript property-style test now compares the legacy `cells[] + Set(cells)` behavior with the allocation-reduced direct-indexing behavior for 10,000 generated line segments. It includes short, medium and long extents, varied directions, and grid-boundary placements. The test asserts that both methods produce exactly the same set of spatial cell keys. The runtime fixture separately verifies nearest-segment/GPS map matching on short and long segments. This confirms equivalence of the cell coverage algorithm under the generated cases; it is not yet a full iPhone test or a production-Chiba route proof.


## 14. Real-data streaming parser / graph-builder experiment (host-side, not production)

The gzip routing JSON was parsed with a streaming tokenizer that consumes decompressed UTF-8 chunks, parses one node/edge record at a time, and never constructs the full 936 MB JSON string. On the Run #16 Chiba routing gzip it recovered:
- 1,941,701 node records
- 4,166,791 directed edge records
- 587 restriction records
- metadata: 6,900 relations found, 587 compiled

No graph objects were built in this parser-only measurement: 18.32 seconds, terminal Node heap ~15.4 MB, RSS ~151 MB. This proves the file can be tokenized incrementally on the host, not that a full offline graph can fit in iPhone memory.

A second experiment fed all 1,941,701 nodes into the current object-based graph builder and then began adding edges. With all nodes and per-node adjacency/spatial structures present, RSS was ~1.04 GB before any edge records were added. At 500,000 edges RSS was ~1.17 GB. The run was intentionally stopped at 500,000 edges. Therefore, simply replacing full JSON.parse with a streaming parser is not enough; the current JavaScript object-per-node graph is the dominant memory consumer.

## 15. CSR typed-array routing prototype (experimental only)

An isolated prototype has been added under `experiments/csr-graph.js`, with a small regression fixture in `tests/csr-graph.test.js`. It constructs dense node indexes and CSR-style typed arrays for:
- E7 coordinates (Int32 lon/lat)
- per-node outgoing-edge offsets (Uint32)
- target node IDs (Uint32)
- edge distance (Float32)
- speed (Float32, preserves fractional km/h)
- flags (Uint16)
- way dictionary index (Uint32)
- via-node no/only restrictions in compact arrays

The prototype exercises directed connectivity, no-turn and multiple only-turn semantics, toll avoidance and route reconstruction. It has two experimental search methods: the original `findPath()` uses JavaScript Map/Set route state; `findPathTypedDijkstra()` represents each arrival state by its incoming directed-edge index, uses Float64 g-scores and Int32 parent-state arrays, and orders work through a Uint32/Float64 typed-array heap. The geometric A* heuristic was removed after differential testing showed it was not proven admissible for the stored edge-cost model. The typed-state method is therefore Dijkstra (zero heuristic), not A*. It still uses a JS Map for start/goal ID lookup and binary-searches CSR offsets when a same-way U-turn restriction needs the previous node. A deterministic 45×45 grid test compares optimal route costs and expanded-state counts. The typed-array byte figure is only the persistent array payload; it is not a measured end-to-end graph heap or a validated mobile memory target. The experimental code is not wired into the app, not built from the live PBF, and not yet equivalent to production navigation.

A real NAVICSR1 binary was generated from the verified Chiba offline package: 1,941,701 nodes, 4,166,791 directed edges, 391,661 way indexes, 353 restricted via nodes and 575 compiled via-node restriction rows. The fixed-width payload is 98,311,232 bytes and the complete file is 98,311,567 bytes (~93.71 MiB). SHA-256: 752835d3cd27fdbeff87833b1d7f0e245aa1adf0e2f8b6c917df6253299fb611. The 587 source turn-restriction records include 12 unresolved way references (four from-way, eight to-way) which the current compiler skips; all via-node references were present. These 12 cases need source-level audit before production use.

This is only the persistent CSR graph payload. It excludes road-name tables, shape geometry, GPS spatial chunks, search indexes, typed-state Dijkstra scratch arrays, browser runtime overhead and future vehicle profiles. The build-time tool resolves OSM node IDs to dense indexes, so production does not need to retain the test prototype's string node-ID Map. The restriction index is sparse: 353 nodes with compiled restrictions rather than an offset entry for every node.

Missing production features include via-way automata, conditional rules, vehicle dimensions/weights, all access/barrier semantics, route guidance names, full GPS spatial indexing and no-route behavior equivalence. Keep the existing production router authoritative until all of these have binary encodings and differential tests. Do not remove the old routing JSON or change app startup yet.


### Typed-state Dijkstra grid measurement (host CI, single run)
A 45×45 bidirectional grid (2,025 nodes, 7,920 directed edges) was used to compare the corrected JavaScript Map/Set Dijkstra against the TypedArray edge-state Dijkstra. Both returned the same optimal cost and expanded 7,915 states. The observed single-run times were 16.64 ms and 6.74 ms respectively; typed-state workspace was 107,340 bytes. This is a single GitHub-host measurement, not a repeatable performance claim or iPhone Safari evidence. The old JavaScript MinHeap had a pop/sink bug that compared children with the old root rather than the new tail element; it was corrected before this successful comparison. The geometric A* heuristic remains disabled, so no A* speedup is claimed.

### Fractional speed precision correction (2026-12-07)
A scan of the first 100,000 real Chiba directed edges found 236 fractional speed values; examples included 48.2802 km/h. The experimental CSR prototype previously rounded speeds into Uint8, which could change fastest-route costs and tie-breaking relative to the reference graph. The prototype now stores speed as Float32 without integer rounding. The fixed-width Chiba base-array estimate consequently rises from 85,812,851 bytes to 98,313,224 bytes (~93.76 MiB), before the separately documented name/spatial/search/browser memory costs. This is still an arithmetic array estimate, not measured iPhone memory.


### NAVICSR1 binary output (experimental, not used by the PWA)
The build-time compiler reads schema-v3 routing JSON/JSON.gz using mmap and strict compiled byte-regex scans. It verifies every top-level node/edge/turn record against the supported record shape before writing a standalone CSR file. CI stores this as a separate experiment artifact; it is not copied into the iPhone offline PWA package. The production app continues to use the JSON routing graph until binary semantics, road names, geometry, GPS spatial indexing and real-device tests pass the acceptance gates.
