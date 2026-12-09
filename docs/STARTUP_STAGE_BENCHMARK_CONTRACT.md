# Startup stage benchmark contract

This is a deterministic harness contract, not a production performance claim.

The measured stages must remain independent so graph, POI and address timings are not conflated:
1. Fetch/read payload bytes from the package store.
2. Decompress JSON/gzip/CSR payload.
3. Decode graph and validate topology.
4. Build POI lookup structures.
5. Build address lookup structures.
6. Signal route-ready and first-map-frame markers.

For every stage capture performance.now() duration, payload byte size, decoded byte size, item count and optional performance.memory values. The browser's performance.memory is non-standard and absent in Safari in many cases; absence is reported as unavailable, never zero. Also collect PerformanceObserver longtask entries where supported.

CI uses the same deterministic fixture payloads and only guards that each stage is invoked exactly once and timings are finite/non-negative. Realistic Chiba timings require the exact verified artifact plus the actual application loader. iPhone report must include model, iOS, Safari, device storage availability, warm/cold state and airplane mode.

Existing tests/graph-memory-benchmark.js is a synthetic node/edge memory comparison. It does not currently measure production gzip read/decode/POI/address index stages or iPhone Safari heap.
