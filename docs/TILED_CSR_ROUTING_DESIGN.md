# Routing graph tiling design study

Status: synthetic design experiment only. No production router, PBF builder, or app runtime code is changed.

## Current evidence
Run #169 contains about 1.945 million nodes and 4.173 million directed edges. The Chiba routing gzip is about 77.4 MB and expands to roughly 937.7 MB of JSON. The fixed-width NAVICSR1 experiment is about 98.3 MB (~93.7 MiB) on disk for its reference graph. Neither compressed file size nor binary file size is a measurement of total iPhone Safari runtime memory.

The current design must preserve SchemaVersion 3 JSON.gz as the canonical reference, MapLibre + PMTiles as a separate map layer, directed edge identity, one-way semantics, access/barrier/vehicle rules, via-node and via-way turn restrictions, conditional rules and exact route differential parity. A coarse topology may guide tile loading but cannot prove a road is legally drivable.

## Three layouts

### A. Full-region CSR
One compact resident graph with dense node coordinates, CSR offsets, directed targets/costs/flags, way IDs and sparse restrictions. It has simple global search and no duplicated route edges, but its arrays, search workspace, restriction state, strings and browser overhead still consume memory. A ~93.7 MiB file does not mean ~93.7 MiB total runtime memory.

### B. Spatial CSR tiles
Each node has one canonical owner tile. Each directed route edge is stored exactly once in its source-node tile. Cross-tile edges create portal references, not duplicate route edges. Geometry has a separate spatial index so a long edge can be referenced from multiple cells without copying its route edge. This allows bounded LRU detail tiles, but distant routes need global reachability and correct corridor expansion.

### C. Hybrid coarse regional index + detailed spatial CSR
A compact regional connectivity/portal index proposes a corridor; exact detailed tiles along the corridor are loaded and validated. This can support long routes without retaining all detailed geometry, but it adds a second graph, atomic generation management, and corridor expansion. Missing/unloaded tiles must never be treated as unrestricted roads or proof of no-route.

## Prototype scope
tools/tiled_graph_partition_prototype.py uses synthetic inputs to test:
- canonical node ownership;
- one copy of every source-directed edge;
- cross-tile portal references;
- separate spatial-edge references for long shapes;
- exact closed-cell coverage for projected grid boundaries, corner touches, antimeridian wrapping and deterministic randomized samples;
- fail-closed spatial-index/portal completeness validation;
- via-node restriction storage at the canonical via-node owner;
- fail-closed handling of missing endpoints, ways, via nodes and unsupported restriction kinds.

The current line/shape sampling is approximate, not an exact geometric supercover. It may miss a cell at a boundary and must be replaced with exact segment/cell intersection before a production spatial index. The WebMercator zoom is a test partition key, not a selected production tile size.

## Required production invariants
1. Stable IDs per immutable region version.
2. Each directed edge stored once; portals/spatial indexes only reference IDs.
3. Every edge endpoint and portal destination explicitly exists.
4. Incoming edge/way state crosses portals so no_* and only_* restrictions remain effective.
5. Concurrent only_* relations combine by intersection.
6. Via-way restriction automata carry relation-local state across all tiles.
7. Conditional access/restrictions use the same Asia/Tokyo rule evaluator as the reference router.
8. Long-edge spatial coverage has no gaps for the defined projected-segment model, including boundary-coincident and corner-touching geometry.
9. Coarse graph proposes loading only; detailed graph validates legal access and final route.
10. A new tile generation activates only after manifest and all tile hashes verify; previous complete generation remains available.

## Acceptance gates
Build all formats from the same pinned PBF. Compare compressed/uncompressed bytes, nodes/edges/restrictions, deterministic ID conservation, host builder RSS/time, iPhone Safari WebKit peak memory where observable, IndexedDB bytes, activation time, search workspace, route latency and map-match latency.

Differential tests must include one-way, barriers/access, bridge/tunnel/layer, toll/speed/vehicle profiles, multiple only_* restrictions, no_*/only_* via-node, via-way automata crossing at least three tiles, long and boundary-aligned edges, disconnected islands, loops, detours, unloaded origin/destination tiles, corridor expansion and no-route cases.

Do not select a production format until at least two alternatives have end-to-end device memory measurements and exact route semantics match the SchemaVersion 3 reference over deterministic and randomized corpora. JSON.gz remains authoritative until then.

## Conclusion
C (hybrid coarse index + detailed bounded tiles) is the most promising hypothesis to measure next, while A remains the simpler baseline. This is not a production decision. The prototype is not a router, does not compile OSM PBF, is not connected to the app, and claims no iPhone memory improvement.
