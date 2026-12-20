# Run #165 NAVICSR1 runtime-fit audit

Date: 2026-12-20
Status: evidence-only audit. No PWA runtime integration and no default-format change.

## Exact artifact inspected

GitHub Actions Run #165:
- Run ID: \`50584649410\`
- Artifact: \`chiba-routing-csr-experimental\`
- Artifact ID: \`17350705587\`
- Binary: \`chiba-routing.csr\`
- Binary SHA-256: \`59717fb7a2191918a748f0911462451bb6b7d2cd16d341e95d16819a275ea582\`
- Metadata: \`chiba-routing.csr.json\`
- Source routing gzip SHA-256: \`24bc33521f53e19120ad0f4ba50aac8000592a4cf43b65d173f90fa8b770bb60\`

The binary header, section descriptors, section lengths, offsets and total file boundary were inspected against the actual artifact. All 14 section ranges were within the file, their sizes summed to 98,476,152 payload bytes, and the 296-byte header plus padding resulted in the declared 98,476,462-byte file.

## Size and representation

| Representation | Exact bytes | Approx. MiB |
|---|---:|---:|
| Schema-v3 routing gzip | 77,317,862 | 73.74 |
| Schema-v3 expanded JSON UTF-8 | 937,708,008 | 894.27 |
| NAVICSR1 binary | 98,476,462 | 93.91 |
| NAVICSR1 typed-array sections | 98,476,152 | 93.91 |

The uncompressed NAVICSR1 file is about 27.4% larger than the gzip file, but only about 10.5% of the expanded JSON byte count. This is a representation comparison, not a browser peak-memory measurement. The GitHub artifact ZIP's compression ratio must not be used as an assumed production transfer size; a production package would need its own distribution/compression policy.

## Exact graph counts and restriction coverage

- Nodes: 1,945,188
- Directed edges: 4,173,606
- Ways: 392,311
- Restricted via-nodes: 375
- Turn relations seen: 610
- Turn rows compiled: 598
- Turn relations skipped: 12
  - 4 missing from-way references
  - 8 missing to-way references
  - 0 missing via-node references

The artifact metadata itself documents that via-way and conditional turn restrictions are not encoded. It also says road names, route geometry and GPS spatial index are absent, and vehicle dimensions/weight restrictions are not represented. These are known functional gaps, not just future polish.

## Potential runtime memory benefit

The binary is structured as fixed-width sections:
- coordinates: two Int32 arrays;
- offsets and edge/way references: Uint32 arrays;
- length and speed: Float32 arrays;
- flags: Uint16;
- compact via-node restriction arrays.

The current \`experiments/csr-graph.js\` loader has a no-copy path when called with an aligned \`ArrayBuffer\`: it creates TypedArray views sharing the original ArrayBuffer. The tests explicitly assert that \`lonE7.buffer\` and \`edgeWay.buffer\` are the same ArrayBuffer.

This is promising because the runtime would not need to create the 937,708,008-byte JSON text string and millions of JavaScript node/edge objects merely to obtain the graph arrays. It does **not** establish that iOS Safari will stay within memory limits.

Important loader detail: when passed a typed-array view rather than an ArrayBuffer, the current loader uses \`Uint8Array.from(...)\` to copy the view bytes into an aligned backing buffer. Passing a view can therefore allocate another full binary-sized buffer. A production caller must use the ArrayBuffer returned by \`Blob.arrayBuffer()\` (or deliberately redesign the alignment path) and release other references after loading.

## Search-time workspace is a separate peak

For the Run #165 counts, the current typed-state Dijkstra allocates:
- \`gScore\`: Float64Array(4,173,607) = 33,388,856 bytes
- \`parentState\`: Int32Array(4,173,607) = 16,694,428 bytes
- fixed search workspace before the heap = 50,083,284 bytes (~47.76 MiB)

So graph arrays plus these two fixed search arrays alone total 148,559,436 bytes (~141.68 MiB), before the priority heap, route result arrays, application state, POI/address data, MapLibre, PMTiles caches, and other WebKit allocations. This is arithmetic from the exact counts, not a measured iPhone process footprint.

The heap begins with 1,024 slots and doubles by allocating new Uint32/Float64 arrays and copying old contents. Its peak capacity and resize-overlap cost are not bounded by the existing \`maxVisitedStates\` option: that option counts expanded states, while stale priority entries can remain in the heap. Before runtime use, define and test an explicit heap-entry budget or an allocation-safe heap strategy. Also measure capacity-growth high-water, not only final \`heap.byteLength\`.

## Existing test evidence — useful, but not Chiba route validation

The repository currently includes:
- binary builder fixture tests (including strict restriction mode and section decoding);
- binary loader fixture tests for header/bounds/corruption and zero-copy ArrayBuffer backing;
- typed-array graph tests for directionality, toll, no/only restrictions and U-turn behavior;
- randomized differential comparison of typed Dijkstra vs reference across 20 generated directed graphs and 960 query/mode/toll combinations;
- a synthetic 45×45 grid timing/equivalence test.

These are meaningful algorithm and format-contract tests. They do not establish route equivalence on the Run #165 Chiba binary against the authoritative JSON package. The required 90 directed IC/JCT OD cases and 181 rural POI route cases have not been demonstrated by these experimental tests.

## Integration blockers / validation gates

Before even considering a runtime experiment, separately implement and test:
1. A stable mapping between existing OSM node IDs / POI snaps / route endpoints and dense CSR node indices. The current binary stores dense indices and coordinates, but not the external node-ID table or a GPS spatial index.
2. Route geometry and destination/road-name integration with the existing MapLibre + PMTiles renderer, without replacing it.
3. Full restriction coverage policy, including explicit rejection or support for via-way/conditional relations and accounting for all 610 seen relations.
4. A heap-entry / resize memory budget and safe failure behavior; never return a partial route on budget exhaustion.
5. Run #165 binary-vs-JSON differential tests over the 90 IC/JCT + 181 rural POI route corpus, including path cost, reachability, one-way and restriction cases.
6. Same-device Safari measurement of load phases, typed-array retained heap, search workspace and heap growth, JS heap (if exposed), process memory (if available), and termination.

## Decision

NAVICSR1 is a credible **separate experimental path** to investigate avoiding the giant JSON.parse object graph. It is not ready to replace schema-v3 JSON.gz:
- the binary is larger than the compressed JSON source;
- runtime integration is absent;
- endpoint/node ID and spatial/geometry/name data are missing;
- 12 of 610 turn relations are not compiled, with via-way/conditional limits;
- search workspace and heap growth add significant memory beyond the graph arrays;
- Chiba real-route differential checks and iPhone Safari measurements are outstanding.

Keep schemaVersion 3 JSON.gz as the authoritative/default graph. Keep CSR default-off and isolated. No merge, deploy, runtime switching, or change to MapLibre/PMTiles.
