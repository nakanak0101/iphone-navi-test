# iPhone NAVI CSR Binary Format Proposal (Draft 0.1)

Status: architecture proposal only. No production loader or package conversion is implemented by this document.

## 1. Goal

Replace the 936,157,774-byte decompressed Chiba routing JSON object tree with a compact, directly addressable binary representation. The PWA should never JSON.parse() the whole routing graph. The server/CI build converts OSM PBF into binary files; the iPhone downloads and stores them, then reads only the arrays and spatial chunks needed by routing and GPS matching.

The existing V1.6.1 JSON graph remains the compatibility/reference format until the binary route engine passes differential tests.

## 2. Proposed file family

- chiba-routing.csr: region-wide directed connectivity, node coordinates, edge costs/flags and sparse via-node restrictions.
- chiba-names.bin: UTF-8 string table and name-index offsets for road names and route labels.
- chiba-spatial/<cell-id>.bin: local edge IDs and any shape/name/class metadata required for GPS nearest-edge matching and route display.
- chiba-manifest.json: schema version, region/version, source PBF timestamp/hash, exact sizes and SHA-256 for every file, coordinate precision, routing profile and compiler counters.

The spatial chunks are independent from the route graph. The CSR graph is region-wide so A* can cross ordinary cell boundaries without loading all geometry. Only the local spatial chunks around the current GPS fix and route corridor need to be resident.

## 3. Container header

All integer/floating fields are little-endian. The implemented experimental v1 header is 296 bytes: a 68-byte fixed header, fourteen 16-byte section descriptors (224 bytes), and four zero padding bytes for 8-byte alignment. Each descriptor contains a uint64 offset and uint64 byte length. The fixed fields are:
- 8-byte magic NAVICSR1
- uint16 major version, uint16 minor version
- uint32 header size
- uint32 flags (zero in v1)
- uint32 node count
- uint32 directed edge count
- uint32 restricted via-node count
- uint32 compiled turn-restriction row count
- uint32 way-index count (includes reserved index 0)
- uint32 section count (14)
- uint64 total file bytes
- uint32 coordinate scale (10,000,000 for E7)
- uint32 length encoding (1 = Float32 kilometres)
- uint32 checksum algorithm (1 = SHA-256 in the sidecar manifest)
- uint32 reserved (zero)

The fourteen descriptors are in the exact order listed in section 4. The loader rejects unknown major versions, unexpected section counts, out-of-file or overlapping ranges, unaligned offsets, incorrect section lengths, unsupported encodings, invalid graph arrays and nonzero reserved fields.

## 4. Region-wide CSR sections

| Section | Type | Element count | Purpose |
|---|---|---:|---|
| Node longitude | Int32 | N | E7 longitude |
| Node latitude | Int32 | N | E7 latitude |
| Node edge offsets | Uint32 | N+1 | CSR adjacency ranges |
| Edge target | Uint32 | E | Dense target node index |
| Edge length | Float32 | E | Kilometres |
| Edge speed | Float32 | E | km/h; fractional source speeds preserved |
| Edge flags | Uint16 | E | Toll, bridge, tunnel, access/profile flags |
| Edge way index | Uint32 | E | Compact way identity used by turn restrictions |
| Restricted node IDs | Uint32 | R | Sorted dense via-node IDs only |
| Restriction offsets | Uint32 | R+1 | Sparse row offsets for each restricted node |
| Restriction from-way | Uint32 | T | Way index |
| Restriction to-way | Uint32 | T | Way index |
| Restriction kind | Uint8 | T | 0=no, 1=only |
| Restriction flags | Uint8 | T | U-turn and future restriction flags |

Here N is node count, E is directed edge count, R is via nodes with compiled restrictions, and T is compiled via-node restriction rows. The sorted sparse restricted-node list avoids allocating one restriction-offset entry for every node.

The format stores one directed edge for each legal travel direction. A reverse edge is never inferred by the reader. The builder is responsible for applying one-way, access and barrier policies before encoding.

## 5. Chiba base array estimate

A real NAVICSR1 binary was generated from the verified Chiba offline package routing graph (N=1,941,701; E=4,166,791; W=391,661; R=353; T=575). The fixed-width section payload is 98,311,232 bytes (~93.71 MiB); the complete file is 98,311,567 bytes (~93.71 MiB), including the 296-byte header and alignment padding. SHA-256: 752835d3cd27fdbeff87833b1d7f0e245aa1adf0e2f8b6c917df6253299fb611.

The sidecar compiler report records 587 turn-restriction records seen, 575 compiled rows and 12 skipped rows: four had a from-way absent from the emitted edge graph and eight had a to-way absent. No via-node was missing. This matches the current prototype's behavior of skipping restrictions whose via node or way indexes cannot be resolved; the 12 cases still need source-level audit before any production switch.

This is a measured binary file size, not an iPhone heap measurement. It excludes road names, route geometry, GPS spatial chunks, search indexes, route scratch arrays, browser overhead and vehicle-profile expansions. The separate estimator and tests are in tools/estimate_csr_bytes.py and tests/test_csr_memory_estimate.py.

Float32 kilometres and Float32 km/h preserve the current CSR prototype's fractional source values more faithfully than integer rounding. Float32 is still less precise than the original JSON Number values; route-cost differential tests against the production reference remain an acceptance gate.

## 6. Search workspace

The current prototype uses findPathTypedDijkstra(), a zero-heuristic Dijkstra search with:
- Float64 g-score per incoming-edge state: 8×E bytes
- Int32 parent state per incoming-edge state: 4×E bytes
- Uint32/Float64 binary heap arrays, dynamically grown with frontier size

At Chiba scale, the fixed g-score + parent arrays alone are approximately 50,001,492 bytes (~47.68 MiB). Heap capacity and frontier peak are additional and must be measured from representative routes. This is why route-state memory is tracked separately from persistent graph bytes. A geometric A* heuristic was tested but disabled after a grid differential mismatch; a future A* variant requires a fresh admissibility proof and randomized differential corpus.

The current experiment still resolves start/goal IDs through a JavaScript Map; production should accept dense node/edge IDs from the local spatial matcher and avoid retaining OSM string IDs in the runtime.

## 7. Spatial chunks and map matching

The full spatial index is not included in the 85.8 MB figure. Its schema needs separate experiments. A v1 chunk should contain:
- cell ID and bounding box
- sorted unique dense edge IDs touching the cell
- optional compact segment geometry if node endpoints alone are not sufficient
- edge name/class metadata references
- chunk byte length, version and SHA-256

The builder must preserve the old nearestSegments() coverage exactly for the same graph and coordinate fixtures. A GPS query should load the current cell and neighboring cells, then request route-corridor chunks as the user moves. Do not load a nationwide spatial index at startup.

## 8. Turn restrictions and vehicle profiles

v1 can represent the existing supported via-node no_* and only_* rules. The format must not imply that unsupported rules have been solved. Later additions need explicit schemas for:
- via-way restriction automata and relation-local reset rules
- conditional restrictions with Asia/Tokyo time-zone evaluation
- vehicle-specific access, height, width, length, weight and axle limits
- conditional access and conditional one-way rules
- barrier and gate policies

A manifest must include compiler counters for found, compiled, unsupported and out-of-graph relations. If an active restriction is malformed or unsupported, the builder must follow the documented conservative fail-closed policy rather than silently dropping it.

## 9. Differential acceptance gates

Before the production app may read the binary instead of JSON:
1. Build JSON and CSR from the same PBF in one deterministic CI run.
2. Compare node coordinates, directed edge endpoints, lengths, speed classes, flags and way identities.
3. Compare exact legal-turn decisions for every compiled via-node fixture, including multiple concurrent only_* relations and U-turns.
4. Compare shortest and fastest route costs and route legality over a deterministic corpus, plus randomly generated origin/destination pairs.
5. Compare no-route behavior, toll avoidance and barrier/access edge cases.
6. Compare nearest-edge GPS matching results for 10,000+ coordinate fixtures, including spatial cell boundaries and long sampled segments.
7. Measure binary build time, peak builder RSS, package size, Safari download/storage time, graph activation heap, route scratch peak and route latency.
8. Test iPhone Safari force-quit/relaunch, reboot, airplane-mode startup, low-storage/quota behavior, route calculation and rerouting.

The JSON route implementation remains the fallback until every acceptance gate passes. No PR merge, Pages deployment or production switch is authorized by this specification.