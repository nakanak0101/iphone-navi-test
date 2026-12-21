# Run #165 CSR priority-queue memory budget model

Date: 2026-12-21
Status: isolated arithmetic prototype and tests only. This does not modify experiments/csr-graph.js or app.js and does not introduce a production limit.

## Exact fixed allocation from Run #165

Inputs:
- Node count: 1,945,188
- Directed edge count: 4,173,606
- CSR typed-array graph sections: 98,476,152 bytes

Existing typed Dijkstra fixed arrays:
- gScore: Float64Array(edgeCount + 1) = 33,388,856 bytes
- parentState: Int32Array(edgeCount + 1) = 16,694,428 bytes
- fixed search arrays: 50,083,284 bytes
- graph sections + fixed search arrays: 148,559,436 bytes (about 141.68 MiB), before priority queue, route arrays, JS object overhead, POI/address, MapLibre/PMTiles, and other WebKit allocations.

## Existing heap representation

The current prototype stores each queue entry as:
- state: Uint32 = 4 bytes
- priority: Float64 = 8 bytes
- total: 12 bytes per capacity slot

The current heap starts at 1,024 slots and doubles. At a resize from C to 2C, old and new state arrays and old and new priority arrays coexist through allocation and copying. The conservative typed-array bytes at that instant are:
- old buffers: C × 12
- new buffers: 2C × 12
- resize peak: 3C × 12

Example: a resize from capacity 1,024 to 2,048 has 12,288 bytes live before growth, 24,576 bytes after growth, and 36,864 bytes during old+new overlap.

## Prototype contract

`tests/csr-heap-budget-model.mjs` models:
- fixed workspace arithmetic for Run #165;
- 12-byte heap capacity slots;
- the existing doubling behavior;
- budget checks before the next allocation, including old+new transient overlap;
- deterministic refusal before an allocation whose transient peak exceeds the specified max heap bytes;
- initial capacity refusal when the initial allocation itself exceeds the budget;
- fail-closed search result contract: no partial `path`, `edgePath`, cost, km or minutes on budget exhaustion.

This is a model only. It does not prove the actual JS runtime's allocation timing, garbage collection, ArrayBuffer reclamation or WebKit process memory. The actual CSR implementation remains unchanged.

## Isolated typed-heap guard prototype

The branch now also includes `experiments/csr-heap-budgeted-prototype.mjs` and a deterministic Node test. This is a separate prototype; `experiments/csr-graph.js`, `app.js`, and the PWA package are not modified.

The prototype tests two independent caps:
- `maxHeapEntries`: maximum allocated heap capacity, checked before doubling.
- `maxHeapBytes`: maximum typed-array heap bytes, including the old+new buffer overlap during a resize.

It checks the initial allocation before constructing arrays and checks the resize peak before asking the allocator for replacement arrays. It only swaps the heap's array references after both replacements are allocated and copied. A refusal or injected typed-array allocation failure therefore leaves the old heap arrays and queued entries intact.

The tests cover:
- identical min-priority ordering to the current CSR `TypedMinHeap` invariant test;
- no-growth and 1,024 -> 2,048 growth boundaries;
- refusal one byte below the 36,864-byte transient peak, before replacement allocation;
- independent capacity-entry cap;
- refusal before initial allocation;
- simulated `Uint32Array`/`Float64Array` allocation failure while preserving the old heap;
- a fail-closed route-result adapter that returns null path/edge path/distance/cost fields and never emits a partial route.

The adapter is a contract test, not a catch block integrated into `findPathTypedDijkstra`. The production CSR route engine still has no heap-byte cap; no production behavior is changed. A usable production cap remains deferred until real iPhone Safari memory measurements exist.

## Design implication

A future real implementation must bound both:
1. expanded states / visited states;
2. heap entry count and byte high-water, including resize overlap.

The budget check must occur before allocating the next arrays. If an operation would exceed the cap, return a failure result with no partial route and leave the current heap intact for normal cleanup. The production cap value must come from actual iPhone Safari measurements and an overall memory budget, not from this host-side arithmetic model.

## Non-goals
- No CSR integration into app.js.
- No change to JSON.gz schema or graph.
- No change to MapLibre/PMTiles.
- No default routing switch, merge, Pages, Firebase or production deployment.
## Chiba route parity corpus: prerequisite gate

The existing Run #149 / Run #153 route-quality review records these aggregate baselines from a fresh Chiba build sourced from `kanto-261217.osm.pbf` (2026-12-17):

- 10 motorway-junction anchors; all 90 directed non-self origin/destination pairs were reachable in the graph-only baseline.
- A separate rural POI sample contained 181 destinations; 174/181 were reachable in the graph-only baseline.
- Removing all `track` edges reduced rural POI reachability to 160/181 (14 previously reachable POIs lost).
- Removing `services` + `rest_area` edges reduced rural POI reachability to 173/181 (one previously reachable POI lost).
- Among the 174 graph-reachable POIs, 114 shortest paths and 25 fastest paths used at least one `track` edge.

These are recorded aggregate values, not a recovered OD/POI case manifest. The exact 10 anchor IDs/coordinates, directed OD rows, 181 POI identifiers/coordinates, and per-case route baselines are not present in the inspected Run #153/Run #149 diagnostic artifacts or the route-audit source branch. Do not fabricate replacement rows or treat a same-sized synthetic sample as the historical suite.

### Graph provenance mismatch

Run #153 baseline graph: 1,945,027 nodes, 4,173,293 directed edges, 90,734 POIs.

Run #165 CSR graph: 1,945,188 nodes, 4,173,606 directed edges, 90,764 POIs.

The node and edge counts differ. Therefore, any recovered Run #153 cases must be rebound/re-snapped to the Run #165 graph; old node indices or CSR edge offsets must never be copied into Run #165. The original geographic anchor/destination coordinates or stable OSM element references are needed for that rebinding. If the historical manifest is recovered only as graph node IDs, the route comparison is not reproducible on Run #165 until the original coordinates or source IDs are recovered.

### Required comparison layers

Keep the results separate; these are different routing contracts:

1. **Graph-only CSR baseline:** directed Dijkstra against the Run #165 CSR arrays, with explicit graph SHA/provenance. This checks graph reachability/cost only.
2. **Turn-aware CSR experiment:** edge-state search applying the supported via-node no/only turn restrictions. This is not full turn-restriction semantics; via-way and conditional turn restrictions remain out of scope unless explicitly implemented and validated.
3. **Production PWA router:** production snapping/nearest-segment selection, virtual endpoint overlay, route geometry/instructions, and production turn semantics. A CSR node-to-node route does not establish parity with this layer.

### Per-case evidence required

Each comparison row must carry:
- case ID and class (IC/JCT OD or rural POI);
- stable origin/destination identifiers and coordinates;
- source graph artifact ID, graph SHA-256, node/edge counts and PBF date;
- snapped graph node/edge for the exact graph version, generated at test time;
- algorithm/layer, routing mode, direction and applicable restriction profile;
- reachable/unreachable result, route cost, path distance/time where defined, visited-state count;
- route edge/way IDs, and a changed-path reason when JSON and CSR differ.

The suite must fail closed unless it receives exactly 90 directed IC/JCT rows and 181 POI destination rows, verifies uniqueness and required fields, and confirms that graph provenance matches the intended package. Report JSON.gz authoritative results first, CSR as experimental comparison, and do not change the default router.

### Current status

Comparison is **prepared at the methodology level only**. Exact historical case rows have not yet been recovered, and no claim of 90/90 or 174/181 parity against Run #165 CSR has been made. This section changes documentation only; it does not change CSR or app runtime behavior.
