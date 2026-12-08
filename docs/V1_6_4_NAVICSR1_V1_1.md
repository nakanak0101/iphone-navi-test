# NAVICSR1 v1.1 — iPhone NAVI memory architecture (experimental)

**Status: isolated experiment only.** This specification and code do not replace the V1.6.1 JSON router in the PWA. The existing JSON implementation remains the default/reference path. CSR activation must remain behind an explicit feature flag until the real Chiba data, browser regressions, storage lifecycle and physical iPhone acceptance gates pass.

## 1. Why this work exists

Run #91 (2026-12-07) produced a valid Chiba package and completed CI, but that result did not solve the iPhone-side JSON loading peak.

Measured on the Run #91 output:

| Item | Measured value | Meaning |
|---|---:|---|
| Chiba routing graph nodes | 1,942,216 | Directed graph vertices |
| Directed edges | 4,167,881 | Routing transitions |
| Unique OSM ways | 391,728 | Way metadata cardinality reported by the review/build |
| Compressed routing JSON | 77,200,937 B | gzip payload |
| Expanded routing JSON | 936,405,941 B | Bytes after gzip decompression |
| Original NAVICSR1 v1.0 payload | 98,337,367 B | Prior experimental binary |
| Basemap PMTiles | 98,901,147 B | Separate visual map payload |

The JSON path still decompresses to a complete string, calls `JSON.parse()`, and converts the object tree to a graph. The `consume:true` option reduces retained duplicate input after graph conversion; it cannot remove the peak created while decompression and `JSON.parse` are in progress.

The existing navigation snap route path also makes a shallow copy of the complete `nodes` and `adjacency` objects for each route. This is a separate allocation problem and is not fixed merely by changing the on-disk graph format.

The intended optimization target is the expanded object-tree and route-workspace memory, not a guaranteed reduction in gzip size. The new v1.1 package size and gzip size have **not yet been measured on the full Chiba dataset**.

## 2. NAVICSR1 v1.1 on-disk format

The magic remains `NAVICSR1`; this is a minor-version extension of the existing binary, not a competing format.

- Major version: 1
- Minor version: 1
- Header size: 536 bytes
- Section count: 29
- All values are little-endian.
- The first 14 sections preserve the v1.0 graph and sparse via-node restriction layout. Existing v1.0 remains readable by the runtime loader.
- Every section has an explicit offset and byte length; the loader rejects unsupported versions, malformed types/counts, range overflow, non-monotonic offsets and unclaimed trailing bytes.

### Sections 0–13 (v1.0-compatible prefix)

| # | Section | Representation |
|---:|---|---|
| 0 | longitude_e7 | Int32 per node |
| 1 | latitude_e7 | Int32 per node |
| 2 | node_edge_offsets | Uint32 CSR offsets, nodeCount + 1 |
| 3 | edge_target | Uint32 per directed edge |
| 4 | edge_length_km | Float32 per edge |
| 5 | edge_speed_kmh | Float32 per edge |
| 6 | edge_flags | Uint16 per edge |
| 7 | edge_way_index | Uint32 per edge |
| 8 | restricted_node_ids | Uint32 sparse node IDs |
| 9 | restriction_offsets | Uint32 sparse CSR offsets |
| 10 | restriction_from_way | Uint32 way index |
| 11 | restriction_to_way | Uint32 way index |
| 12 | restriction_kind | Uint8: no / only |
| 13 | restriction_uturn | Uint8 boolean |

### Sections 14–28 (v1.1 additions)

| # | Section | Representation |
|---:|---|---|
| 14 | way_osm_id | Uint64 per way |
| 15 | way_name_string_index | Uint32 into shared string table |
| 16 | way_highway_string_index | Uint32 into shared string table |
| 17 | way_bridge_string_index | Uint32 into shared string table |
| 18 | way_tunnel_string_index | Uint32 into shared string table |
| 19 | way_layer | Int16 per way |
| 20 | way_toll | Uint8 per way |
| 21 | way_oneway | Uint8 per way |
| 22 | string_table_offsets | Uint32 UTF-8 byte offsets |
| 23 | string_table_utf8 | Concatenated UTF-8 byte payload |
| 24 | spatial_cell_x | Int32 cell X coordinate |
| 25 | spatial_cell_y | Int32 cell Y coordinate |
| 26 | spatial_cell_offsets | Uint32 CSR offsets, cellCount + 1 |
| 27 | spatial_edge_ids | Uint32 edge IDs in each cell |
| 28 | heuristic_bounds | Float64[2]: shortest distance ratio / fastest effective speed |

The `edge_way_index` array is the edge-to-way lookup. The way table avoids repeating road-name strings in every edge record. The unique string table is indexed by Uint32 values, with empty string at index 0.

The spatial cell size is 0.005 degrees. Each cell stores a CSR list of edge IDs. The builder mirrors the current graph's short-edge rectangle rule and long-edge sampled 3×3 neighborhood rule. The index stores candidates only; exact nearest-segment projection, heading score and bridge/tunnel/layer ambiguity checks still need to be performed at query time.

## 3. A* lower bounds and quantization

Costs are calculated from the actual stored arrays (Float32 edge length/speed and E7 coordinates), not the higher-precision source JSON.

For shortest mode:

`h(n)=greatCircle(n,goal) × min_e(length_e / greatCircle(e))`

The stored lower bound is reduced by a factor `1 - 1e-6`.

For fastest mode, the existing V1.6.1 edge-cost denominator is `max(5 km/h, edge.speed)`. Therefore the global effective speed bound must use the same floor:

`max_e(greatCircle(e) × max(5,speed_e) / length_e)`

The stored upper speed is increased by `1 + 1e-6`. This prevents a geometric heuristic from overestimating the remaining cost when a road's tagged speed is below 5 km/h.

A previous unit-test assertion incorrectly assumed the edge length / geometric distance ratio was 1. The Run #99 failure exposed that test assumption. It has been replaced with a recomputation from the quantized values. The later builder update also added the 5 km/h speed floor; its full CI verification is pending.

## 4. Typed-state A* and legacy compatibility

The experimental runtime adds a typed-array A* search. Unrestricted nodes use one state per node. At restricted nodes, the intended state identity is:

`(node, incomingWay, incomingFrom)`

Parallel incoming edges with the same tuple should share one state. Parent edge identity is kept separately so route reconstruction can still identify the actual edge used.

The current implementation also retains the V1.6.1 JSON router's multiple `only_*` rule behavior (union / any matching allowed exit) for exact compatibility. A separate V1.6.3 design document proposes intersection semantics. These are conflicting policies and must not be changed implicitly during a memory optimization. A product-level decision and dedicated route fixtures are required before changing that behavior.

The runtime loader supports NAVICSR1 v1.0 and v1.1. A first-byte payload detector, schema-v3 JSON loader path, full `graph.nodes` / `graph.adjacency` read-only Proxy facade, and navigation snap overlay still require completion before this can be wired into the PWA.

## 5. Default and fallback policy

1. V1.6.1 JSON remains the production reference and default.
2. NAVICSR1 remains opt-in / experimental.
3. A missing, invalid or unsupported CSR payload must fall back to JSON only when the caller explicitly allows fallback and the JSON asset is available.
4. A route search budget failure must return an explicit failure; never retry unrestricted routing.
5. Never silently convert an unknown vehicle/turn constraint to pass.
6. No Pages deployment or PR merge is part of this experiment.

## 6. Validation still required

### CI / deterministic software checks
- v1.0 backward load and v1.1 extended section parsing
- bad magic, header, descriptor, string index, spatial offset and edge reference rejection
- A* heap invariants and typed-state shortest/fastest routes
- at least several hundred deterministic random OD comparisons against the original V1.6.1 JSON router, including toll avoidance, no-route outcomes and multiple `only_*` relations
- builder validation against a complete real Chiba source package
- global random sampling over nodes, edges and way metadata, not only the first portion of the graph
- record Node `process.memoryUsage()` before/after binary load and route search. These are Node process measurements, **not iPhone Safari or WebKit measurements**.

### Full Chiba data
- rebuild the complete v1.1 CSR
- compare every emitted node coordinate / edge target / cost / speed / edge-way / way metadata against the source routing JSON, using random samples distributed over the entire index ranges and exact count checks
- compare spatial-cell candidate coverage and nearest-segment results against the JSON reference across cell boundaries, high latitudes in the dataset and long edges
- compare several hundred real Chiba origin/destination pairs in both shortest and fastest modes, with and without toll avoidance
- record builder peak RSS, output bytes, gzip bytes, load time and Node `process.memoryUsage()`

### Real iPhone acceptance (not yet completed)
- iPhone XR / Safari version under test
- first load and repeat load time
- WebKit process memory / tab reload / memory-pressure behavior
- offline relaunch in airplane mode
- GPS nearest-road and grade-separated-road matching
- route snaps and virtual-edge overlay
- route recalculation time and route instruction equivalence
- IndexedDB persistence, quota, eviction and reload
- foreground/background/screen lock/force-quit GPS lifecycle

CI success does not imply any of these physical device gates passed.

## 7. Implementation boundary

This branch is isolated from PR #2. The source JSON router and Run #91 package remain unchanged. No application startup, service-worker manifest, route UI or deployed Pages behavior is switched to CSR by the v1.1 format work alone.
