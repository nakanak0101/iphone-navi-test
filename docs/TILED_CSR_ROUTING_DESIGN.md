# Routing graph tiling design study: global CSR vs spatial CSR vs hybrid

Status: synthetic design experiment only. No production route loader, PBF builder or runtime routing code is changed.

## 1. Evidence and constraints

The current Run #169 Chiba route graph is about 77.4 MB compressed and approximately 937.7 MB after gzip expansion into JSON. It contains roughly 1.945 million nodes and 4.173 million directed edges in that package. The object graph builder then creates node objects, adjacency arrays, per-edge objects and spatial indexes, so several large representations may coexist. A previous host streaming-builder experiment reached approximately 1.04 GB RSS after node object construction and approximately 1.17 GB after 500,000 edges; it was stopped before completing the graph. These are host-side observations, not iPhone Safari measurements.

A separate NAVICSR1 experimental binary has been generated from a verified Chiba reference graph with 1,941,701 nodes and 4,166,791 directed edges. The fixed-width file is 98,311,567 bytes (~93.71 MiB), including header and alignment. This is a stored file size, not an in-memory Safari heap measurement. The prototype still lacks production-complete via-way/conditional restrictions, vehicle dimension rules, all access/barrier semantics, route names, geometry and GPS spatial lookup.

The design must preserve:
- SchemaVersion 3 JSON.gz as the canonical backward-compatible reference until differential acceptance gates pass.
- The current MapLibre + PMTiles map stack. PMTiles stays a separate on-demand map layer; it is not merged into route graph tiles.
- Directed edge identity and one-way semantics.
- Via-node / via-way restriction state across every tile boundary.
- Access, barrier, bridge, tunnel, layer, toll, speed, vehicle-profile and conditional rule semantics.
- Exact detailed graph validation as the authority for the final route. Coarse topology may guide loading, but it must never be presented as proof that a road is drivable.

## 2. Three candidate layouts

### A. Full-region CSR (single resident connectivity graph)
Store dense node coordinates, CSR offsets, directed edge targets/costs/flags, way IDs and sparse restriction records in one compact binary. Keep strings and GPS/spatial geometry in separate on-demand files.

Advantages:
- Global A*/Dijkstra can cross the entire region without graph-tile lookup.
- No duplicated route edges between spatial chunks.
- Simple, deterministic binary validation and direct typed-array traversal.

Risks:
- The fixed resident arrays already represent a meaningful memory floor. Search workspaces, route states, restriction automata, way/name tables, browser overhead and spatial indexes are additional.
- The approximate 93.71 MiB binary size must not be mistaken for total runtime memory.
- If full arrays cannot stay resident safely on iPhone, a single CSR binary does not solve the mobile memory problem by itself.

### B. Spatial CSR tiles (all detailed edges partitioned by map cell)
Partition detailed graph records into spatial cells. Each node has one canonical owner. Each directed edge is stored exactly once in the tile of its source node; cross-tile exits get portal references to the destination tile. Spatial geometry may reference one edge from multiple cells without duplicating the route edge.

Advantages:
- Detailed graph bytes can be fetched/activated by local area or route corridor.
- A bounded LRU can evict unpinned detail tiles.
- Long geometry can be indexed in every spatial cell it intersects.

Risks:
- A short route can cross a tile boundary; a route spanning distant cells needs a global reachability mechanism.
- Turn restrictions at a via node must be evaluated with the incoming directed edge/way state, including multiple concurrent only_* relations.
- A local-only tile set cannot prove there is no route when an unloaded tile might connect the graph.
- Long edges and shapes need exact spatial coverage; point sampling alone may miss a cell at a boundary.

### C. Hybrid coarse regional index + detailed spatial CSR tiles
Keep a compact regional connectivity/portal index available for coarse route planning. Load exact detailed graph tiles along an origin/destination corridor and an expanding neighbourhood. The coarse result is a load hint only; the detailed graph is used to validate and calculate the final route with legal restrictions.

Advantages:
- Provides regional connectivity without requiring all detailed geometry/attributes in memory.
- Detailed route tiles can remain bounded and LRU-evictable.
- Supports cross-prefecture/distant routing better than a purely local tile cache.

Risks:
- Requires a correct coarse index that preserves connectivity; omitted connectors must fail closed.
- Exact route costs and turn restrictions must be checked in detailed tiles.
- If corridor expansion finds a coarse path but not a legal detailed path, the corridor must expand or return a real no-route; it cannot silently bridge missing graph data.
- More build/runtime complexity, versioning and atomic download requirements.

## 3. Proposed experiment, not a selected production architecture

The synthetic prototype in tools/tiled_graph_partition_prototype.py tests the partition mechanics only:
- XYZ/WebMercator tile IDs are used as one deterministic spatial partition key.
- Nodes are assigned one canonical tile owner.
- Each source-directed edge is stored once in its source-owner tile.
- A cross-tile directed edge adds a portal reference to its destination tile.
- Shape sampling produces a separate spatial-edge reference list, so a long edge can be found from multiple cells without copying the route edge.
- Via-node restrictions are stored with the canonical via-node owner and reference dense way indexes.
- Missing endpoints, missing restriction via/way references and unsupported restriction kinds fail closed.

The prototype uses deterministic synthetic data only. Its edge-shape sampling is not an exact geometric supercover algorithm; this is a known limitation and must be replaced by exact segment/cell intersection before any production spatial-index build.

The tile zoom is a configurable prototype index, not a committed production grid size. The eventual graph tile partition may use a quadtree, fixed metric grid or a graph-native region hierarchy rather than WebMercator tiles. Map tile IDs and routing graph storage units are independent concepts.

## 4. Boundary invariants required before a real builder

1. Stable node, way and directed-edge IDs across a single immutable region version.
2. Every directed edge is stored exactly once in route data; portal and spatial indexes only reference its ID.
3. Every source edge endpoint exists; no missing endpoint is inferred.
4. Every portal points to an explicit destination tile and destination node.
5. Turn restriction state follows incoming edge/way IDs across a portal; no restriction is lost at a boundary.
6. Concurrent only_* restrictions combine by intersection, matching the reference router.
7. Via-way restrictions carry relation-local automaton state across every intermediate tile.
8. Conditional restrictions and conditional access use Asia/Tokyo semantics and the same clock/rule evaluator as the reference router.
9. Long geometry indexes all intersected cells without gaps. Spatial-only duplicates never become duplicate route edges.
10. Unknown/unloaded tiles are not treated as unrestricted roads or as proof of no-route.
11. The coarse graph can propose a corridor only. The exact detailed graph validates access, barriers, direction, turn rules and vehicle restrictions.
12. A downloaded generation is not activated until its tile manifest and every referenced tile/chunk hash have verified; prior complete generation remains available.

## 5. Differential and memory acceptance gates

Build all candidates from the same pinned OSM PBF and report:
- compressed bytes and uncompressed bytes per family;
- node/edge/restriction counts and directed edge ID conservation;
- builder wall time and peak host RSS;
- browser download and IndexedDB storage bytes;
- JS heap, WebKit process peak/RSS where observable, and activation time on actual iPhone Safari;
- route search workspace size and high-water mark;
- route latency and map-match latency.

Differential fixtures must include:
- one-way roads and reverse-edge absence;
- barriers and access restrictions;
- bridge/tunnel/layer separation;
- toll avoidance, speed and vehicle-class rules;
- multiple simultaneous only_* restrictions;
- no_* and only_* via-node restrictions;
- via-way restriction automata spanning at least three tiles;
- long edges crossing several cells and boundary-coincident edges;
- disconnected regions, isolated islands, high-degree junctions, loops and detours;
- origin/destination in tiles that are not initially loaded;
- corridor expansion, reroute, no-route and missing-tile failure cases.

Do not choose the production format until at least two alternatives have measured end-to-end memory, and the full route semantics match the schema-v3 JSON reference over the deterministic + randomized corpus. The existing JSON path stays authoritative until then.

## 6. Current conclusion

The most promising hypothesis to measure next is C (hybrid coarse regional connectivity plus detailed bounded spatial tiles), with A (compact full-region CSR) retained as the simpler baseline. This is only a hypothesis based on the memory constraints and distance-routing requirement; no production decision is made by this branch.

The current prototype is not a router, does not include a PBF compiler, is not connected to the app, and does not claim iPhone memory improvement.