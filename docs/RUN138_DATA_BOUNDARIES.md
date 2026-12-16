# Run #138 data and compatibility boundaries

Run ID: `49703370871`  
Event: `pull_request`  
PR: `#16`  
PR head: `5e756d1f08fd420be62ca1ec4adcca96c7601da8`  
Workflow checkout / merge ref: `6cac418bc6c3278eced9b8756210e25ea0334b8f`  
Source PBF: `kanto-261215.osm.pbf` (2026-12-15; fresh source build)

## Verified production package values

| Metric | Run #138 |
|---|---:|
| schemaVersion | 3 |
| Nodes | 1,944,978 |
| Directed edges | 4,173,284 |
| Routing gzip bytes | 77,309,425 |
| Routing decompressed bytes | 937,632,805 |
| POIs | 90,723 |
| PMTiles bytes | 98,985,992 |
| OSM restriction relations seen (source PBF scope) | 6,940 |
| Compiled regional turn restrictions | 609 |
| Unsupported semantics (source PBF scope) | 1,018 |
| Malformed (source PBF scope) | 770 |
| Filtered by profile (source PBF scope) | 19 |
| Compiled candidates outside regional graph | 4,524 |

The primary restriction accounting categories reconcile to 6,940. Scope is source-PBF-wide except `regionalGraph` counts. Do not describe the source-PBF-wide dimensions as Chiba-only counts.

## NAVICSR1 experimental artifact

The standalone CSR experiment is separate from the production catalog and is not loaded by the PWA.

| Metric | CSR artifact |
|---|---:|
| Format | NAVICSR1 1.0 |
| Nodes | 1,944,978 |
| Directed edges | 4,173,284 |
| Ways in manifest | 392,250 |
| Compiled turn rows | 597 |
| Skipped turn rows | 12 |
| Binary bytes | 98,468,141 |
| Build elapsed | 31.648 s |

The CSR build manifest reports 392,250 ways (its way index reserves index zero as a sentinel). A separately calculated number of distinct way IDs appearing on edges must not be conflated with manifest way-table entries. Any one-entry difference requires an explicit sentinel/unused-entry explanation before changing format semantics.

CSR 1.0 limitations:
- no road names, route geometry, or GPS spatial index;
- no via-way or conditional restriction encoding;
- no vehicle dimension/weight restriction encoding;
- current edge flags are bit0=toll, bit1=bridge, bit2=tunnel;
- production JSON schemaVersion 3 remains authoritative; CSR remains experimental and default-off.

Do not introduce CSR 1.1 until the flag semantics and priority between duplicated edge/way attributes are specified in one canonical document and covered by tests.

## Graph quality gates still open

Run #138's package build and integrity checks do not prove that every directed edge is a motor-vehicle-legal road. The build source code is not shipped inside the offline package artifact; classification decisions must be reviewed against the exact builder source archive / workflow checkout, not inferred from the runtime package.

Required before accepting a vehicle-road filter:
- publish per-highway edge counts before and after;
- decide track, road, rest_area, services and service subtype handling from source tags;
- exclude non-motorway features such as platform, corridor, elevator, bus_stop, planned, crossing, raceway and busway unless a documented motor-vehicle access rule supports them;
- rerun all golden OD cases and report reachability;
- retain schemaVersion 3 JSON.gz schema and field compatibility;
- report edge-count, CSR bytes and package-size deltas.

SCC and snapping acceptance must use a directed-graph SCC implementation and retain evidence of all 20 anchors. A bitset for largest-SCC preference belongs only in the experimental CSR version until it has been validated independently.

## Test and device boundary

Run #138 CI build-and-validate job succeeded. That is not an iPhone test. Physical iPhone Safari memory, IndexedDB quotas, map rendering, route timing, GPS accuracy, and end-to-end route legality remain unverified.

No Pages deployment, Firebase deployment, PR merge, or production switch is part of this record.


## Run #139 validation-only rerun (2026-12-16)

Run ID: `49777067157`  \
PR head: `b67a5a72c6882c6ac90fe3707a12514f67f47235`  \
Conclusion: all 36 workflow steps succeeded, including the 23 V1.6.3 routing-contract tests.

**This was not a fresh OSM source build.** The workflow's Geofabrik host preflight failed and the build reused the previously verified snapshot:
- source PBF: `kanto-261214.osm.pbf` (2026-12-14);
- source snapshot commit: `c608eb03dfa583ace90c0fc3894d72d01c6cbaa8`;
- `freshSourceBuild=false`; workflow log explicitly says this snapshot was used only for runtime and PMTiles validation, not as evidence of a fresh OSM build;
- reused-data graph report: 1,944,936 nodes, 4,173,198 directed edges, 90,715 POIs.

These counts differ from Run #138 because the input snapshot is different. They must not replace or be compared as a like-for-like fresh-data result against Run #138.

Run #139 artifacts:
- offline package: artifact `16988331521`, 188,177,292 bytes, SHA-256 `d794e6e02467f13738b2183c6345c33cdf5cb8435432df70550e1bb734517342`;
- standalone CSR experiment: artifact `16988208116`, 39,793,110 bytes, SHA-256 `fd2b28a451cf86915ac21f29e7cf7ccf79acd8d3e54805b124ad2a688c54f4df`;
- diagnostics: artifact `16987084303`, 3,394 bytes, SHA-256 `7c3226fce25ccf4acd789d7a85e01d74e3fc4b7941942bc1115b96a73c6a4980`.

Run #139 confirms the current test and packaging path against the reused snapshot. It does not advance the OSM freshness date, prove new-road-class filtering, or establish iPhone Safari behavior.
