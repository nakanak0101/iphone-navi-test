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