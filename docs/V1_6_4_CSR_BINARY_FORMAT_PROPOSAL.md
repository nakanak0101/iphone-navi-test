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

All integer/floating fields are little-endian. The header is fixed-size and aligned to 8 bytes. The first format revision should use a 320-byte header: 64 bytes of fixed fields, fourteen 16-byte section descriptors (224 bytes total), and 32 reserved bytes for forward-compatible extension. Each section descriptor contains a uint64 offset and uint64 byte length. The fixed fields are:
- 8-byte magic NAVICSR1
- uint16 major version, uint16 minor version
- uint32 header size
- uint32 flags
- uint32 node count
- uint32 directed edge count
- uint32 restricted via-node count
- uint32 turn-restriction row count
- uint32 way-ID dictionary count
- uint32 road-name count
- uint64 total file bytes
- uint32 coordinate scale (10,000,000 for E7)
- uint32 length unit (millimetres in v1)
- uint32 checksum algorithm identifier
- 32 reserved bytes set to zero

The loader must reject unknown major versions, out-of-file section ranges, overlapping sections, unaligned offsets, invalid counts and nonzero reserved fields.

## 4. Region-wide CSR sections

| Section | Type | Element count | Purpose |
|---|---|---:|---|
| Node longitude | Int32 | N | E7 longitude |
| Node latitude | Int32 | N | E7 latitude |
| Node edge offsets | Uint32 | N+1 | CSR adjacency ranges |
| Edge target | Uint32 | E | Dense target node index |
| Edge length | Uint32 | E | Millimetres |
| Edge speed | Float32 | E | km/h; preserves fractional speed values |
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

Using the verified Run #31 build counts (N=1,941,701; E=4,166,791; R=587; T=587), the currently proposed fixed-width sections require 98,313,224 bytes (~93.76 MiB), before names, spatial chunks, header/alignment, typed-state Dijkstra workspace growth, browser runtime overhead and any extra vehicle profile arrays.

This is a byte arithmetic estimate, not a measured binary build or an iPhone heap measurement. The separate Python estimator and tests are in tools/estimate_csr_bytes.py and tests/test_csr_memory_estimate.py.

Using millimetre lengths instead of Float32 km changes the edge-length array to the same 16,667,164 bytes (Uint32 per edge), while making units explicit and deterministic. Speeds use Float32 km/h to preserve fractional source values. A scan of the first 100,000 real Chiba directed edges found 236 fractional speed values, including 48.2802 km/h. Float32 still has finite precision; differential route-cost tests must validate its impact against the production Number-based reference.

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

## 10. Experimental encoder/decoder

The isolated branch adds `experiments/csr-binary.js` and `tests/csr-binary.test.js`. The prototype writes the 320-byte NAVICSR1 header and all 14 fixed-width sections, aligning each section start to 8 bytes. Its fixed fields include way-ID dictionary count so every edge/restriction way index can be range-checked during load.

For this experimental v1 layout:
- Node coordinates: two Int32 E7 arrays.
- Adjacency: Uint32 offsets and targets.
- Edge length: Uint32 millimetres (rounded to nearest mm from the experimental Float32 km input).
- Edge speed: Float32 km/h, preserving fractional source speeds.
- Edge flags and way indices: Uint16 / Uint32.
- Via-node restrictions: sorted restricted-node list, sparse offsets, Uint32 from/to way IDs, Uint8 kind and U-turn flag.
- Road names remain in a separate file; header road-name count is zero in this prototype.

The reader checks magic/version/header size, flags, declared total file size, coordinate/length/checksum identifiers, reserved bytes, exact section sizes, 8-byte alignment, section bounds and overlaps, endpoint/index ranges, CSR offset monotonicity, sorted restricted-node IDs, restriction value ranges and way index ranges.

The encoder is experimental and currently materializes a complete Uint8Array output buffer. It is not a streaming writer, not a Chiba binary build, and not an iPhone implementation. The round-trip test compares shortest/fastest route reachability, selected path, toll avoidance and route-cost tolerance on a small graph. The mm conversion is a quantization choice that still needs differential testing over a representative Chiba route corpus before format freeze.

## 12. Latest zero-copy decoder test (Run 47723283217)

The decoder now uses the original input ArrayBuffer as the backing store for each aligned fixed-width section when the host is little-endian and the absolute section offset satisfies the typed array's element alignment. The binary layout aligns all section starts to 8 bytes, so a normal full ArrayBuffer can expose Int32/Uint32/Float32/Uint16/Uint8 views directly without duplicating their section bytes.

The decoder also retains edge lengths in the Uint32 millimetre section. It no longer allocates a second Float32 kilometre array. The experimental CSR router's edgeLengthKmAt() helper reads either an in-memory edgeLengthKm array or converts one edgeLengthMm element to km on demand. The encoder can re-use a binary-backed graph's Uint32 mm array when writing a new file.

Run 47723283217 completed successfully with checks for:
- aligned section views sharing the original binary ArrayBuffer (coordinates, edge targets, edge lengths, speeds);
- no duplicated edgeLengthKm array in a decoded binary graph;
- unaligned Uint8Array subviews taking a safe-copy path;
- re-encoding a decoded graph from the existing mm array;
- round-trip route reachability/path/cost for fastest/shortest and toll avoidance;
- malformed magic/version/total length/section ranges/sizes/overlaps/reserved bytes and out-of-range edge targets being rejected.

This removes fixed-section copies from the normal aligned decode path. It does not make the whole loader production-ready: the compatibility decoder still builds a JS node-ID string array and Map plus a way-ID string array; those should be removed by making the production router and GPS matcher operate on dense numeric IDs. The encoder still materializes an output Uint8Array, and manifest SHA-256 verification must be wired to the package download/activation workflow. No real Chiba CSR archive has been generated from PBF yet, and no iPhone Safari test has been performed.
## 13. Dense numeric IDs in the decoder

The binary decoder no longer creates a JavaScript array of node-ID strings, a nodeIndex Map, or a way-ID string array. The decoded graph retains only the numeric wayCount and fixed-width sections. The experimental route APIs accept either the original string ID (when a normal in-memory graph has a Map) or a dense numeric node index (when a binary graph has no Map). Output paths are likewise strings for the legacy graph and numeric IDs for the binary graph.

The round-trip test asserts these JS lookup structures are absent after decode, and compares both the reference Map/Set route algorithm and TypedArray route algorithm using dense numeric IDs. The external OSM ID-to-dense ID mapping is a build-time responsibility; POI/address/GPS snapping will need compact lookup files, not a re-created million-entry JavaScript Map.