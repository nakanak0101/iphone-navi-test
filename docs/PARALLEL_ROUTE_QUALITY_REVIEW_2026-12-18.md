# Run #153 Parallel Route-Quality Review (2026-12-18)

## Scope

This is a read-only investigation plan and baseline record. It does not modify the graph builder, schemaVersion 3 payload, production router, CSR loader, POI snapping, or route eligibility. The Run #149 / Run #153 graph artifacts remain the Before baseline until a controlled candidate is measured.

## Verified baseline

The Run #149 fresh Chiba graph and Run #153 diagnostic build use the same dated source snapshot, `kanto-261217.osm.pbf` (2026-12-17). Run #153 is a fresh rebuild of that same dated PBF, not a newer source date.

- 1,945,027 nodes; 4,173,293 directed edges; 90,734 POIs.
- All 90 directed non-self OD pairs among ten motorway-junction anchors were reachable in the graph-only baseline.
- Directed shortest-distance detour ratio: median 1.261, P95 1.963, maximum 2.270.
- The maximum was 千葉北IC → 佐倉IC: 26.055 km graph distance versus 11.479 km straight-line distance. The 418-edge shortest path traversed one edge on 酒々井PA outbound `rest_area` way 444687410 and 11 `track` edges on way 590937550.
- An in-memory removal of all `track`, `services`, and `rest_area` edges kept this IC pair reachable at 26.203 km (+148.6 m). This single OD result is not sufficient to approve a global filter.
- In the separate 181-record rural POI test set, the baseline reached 174/181. Removing all `track` edges reduced reachability to 160/181 (14 lost); removing `services` + `rest_area` reduced reachability to 173/181 (one lost).
- In that rural sample, 114/174 baseline shortest paths and 25/174 fastest-edge-time paths used at least one `track` edge. Therefore track is not a disposable class.

See `RUN149_FRESH_BUILD_HIGHWAY_AUDIT.md`, `RUN149_TURN_AWARE_IC_OD_AUDIT.md`, and `RUN153_REGIONAL_TAG_CROSSTAB_AUDIT.md` for the detailed measurements and caveats.

## Separate routing layers that must not be conflated

1. **Graph-only OD baseline:** directed Dijkstra over the CSR graph, without production JavaScript route snapping, all turn restrictions, traffic, or real driving validation.
2. **Turn-aware edge-state experiment:** a separate harness that reapplies the compiled via-node `no_*` / `only_*` transitions. It is not the production PWA router end-to-end.
3. **Production router:** `nearestSegments()`, virtual endpoint edges, and `findPath()` can select different paths than nearest-node CSR Dijkstra. Snap candidate composition must be recorded.
4. **Real driving legality:** neither graph reachability nor compiled turn-row parity proves legal entrance access, physical passability, or permitted journey purpose.

The ten-IC directed matrix was also checked against currently compiled via-node turn rows. A separate turn-aware rerun covered the affected pairs; unsupported via-way and conditional restrictions remain outside that validation.

## Next parallel route checks

For each candidate policy change, preserve and report:

- All 90 directed IC/JCT pairs: reachable / unreachable, distance, edge-time estimate, detour ratio, edge count, selected highway-class composition, OSM way IDs, and exact direction.
- All 181 rural POIs: reachable / unreachable, nearest-node snap distance, selected endpoint way, path highway composition, distance and edge-time delta.
- PA/SA cases: facility identity, candidate entrance/access way, carriageway direction, and whether a route used a facility boundary feature.
- Turn checks: number of applicable compiled rows, violations, unsupported relation classes, and any same-way immediate reversal.
- Graph/package deltas: nodes, edges, zero-edge retained ways, routing gzip bytes, CSR bytes, PMTiles bytes and SHA-256.

## Acceptance gates

A proposed road-class change is not accepted solely because a major-road OD remains reachable. It must also:

1. preserve the 181-record rural reachability baseline unless each lost destination is explicitly explained and accepted;
2. avoid routing through a facility outline when a verified entrance/access road is available;
3. preserve one-way direction and the current supported via-node turn semantics;
4. preserve POI search/display identity even when a feature is not a road edge;
5. include before/after way IDs and explain every changed/lost path;
6. leave schemaVersion 3 as the authoritative routing payload and CSR/NAVICSR1 default-off.

## Status

This document is a parallel review checklist and records previously verified Run #149 / #153 results. It does not claim that Run #155 has completed, that any candidate filter has been implemented, or that iPhone Safari / physical-device routing has been validated.


## Run #155 completion and baseline continuity

Run #155 (workflow ID `50303935887`) completed successfully on 2026-12-18. It used a fresh build from the same dated `kanto-261217.osm.pbf` snapshot (2026-12-17), not a newer PBF date.

- Graph counts remain 1,945,027 nodes, 4,173,293 directed edges and 90,734 POIs.
- Run #155 NAVICSR1 binary is 98,468,918 bytes and has SHA-256 `c3252e5d7f9f3e221b1d4ca1837c388ecb59bf881cdafbd3bf25f357cec88805`, exactly the same binary hash as Run #153.
- Run #155 PMTiles remains 99,001,018 bytes with SHA-256 `3c37a7e8085256e31480f91c431722d3a6e812e27cb89a85f95b0adaa09c8c74`, also identical to Run #153.
- The CSR ZIP wrapper/manifest differs, but its embedded CSR binary is byte-identical. The experimental CSR remains outside the PWA and default-off.
- Routing gzip is 77,340,613 bytes, 9,779 bytes larger than Run #153's 77,330,834 bytes. The new joint-tag/effective-access report extends diagnostic metadata; this size delta is not a measured routing-runtime memory change.
- The source-PBF restriction accounting reports 6,941 relations: 610 compiled, 4,524 outside graph, 1,018 unsupported semantics, 770 malformed, and 19 filtered by profile. The 610 compiled rows are the same via-node restriction count used in the earlier route audits; unsupported semantics remain a coverage gap.

This continuity confirms that Run #155's new access diagnostics did not change the core CSR graph binary or PMTiles archive. It does not prove production JavaScript route selection or real-world legal access, and the 90/181 route-quality baselines still require the same explicit graph-only / turn-aware / production-router caveats.

## Run #158 fresh-source candidate audit and PMTiles validation (2026-12-18)

Run #158 (`50313478924`, commit `95407953a2d19fdb57c31b1ea0ffe0bf9399d9ea`) completed successfully. Its build report explicitly records `freshSourceBuild=true` and `mode=fresh-geofabrik-source-build` for `kanto-261217.osm.pbf` dated 2026-12-17. This is a fresh build of that dated snapshot, not a newer PBF date.

### Graph/package continuity

- 1,945,027 nodes; 4,173,293 directed edges; 90,734 POIs.
- `chiba-routing.json.gz`: 77,434,953 bytes; SHA-256 `a7e68093cf0cffca1bb48cd95b02be726a8d7567ef268fed464ae381ce5b8561`.
- `chiba.pmtiles`: 99,001,018 bytes.
- The build report's `dataSnapshot.freshSourceBuild=true` and the successful way-candidate freshness gate establish that the way audit was produced from this fresh source build.
- Step 37 applied the PMTiles streaming patch and passed storage compatibility regressions. Step 38 validated the streaming source against the actual generated Chiba PMTiles archive and catalog. Both completed successfully.
- The CSR binary report from this run shows 1,945,027 nodes, 4,173,293 edges, 375 restricted nodes, 598 stored restriction rows, 392,282 ways, and a 98,468,586-byte binary. CSR remains experimental, outside the PWA package, and default-off.

### Regional way-candidate review counts

The report scope is `regional_bbox_retained_ways_only`; it is not a count of all OSM source ways, not a route-edge count, and not a recommended exclusion list. The per-highway reason counts overlap and must not be added as mutually exclusive totals.

| highway value | candidate ways | diagnostic reason counts |
|---|---:|---|
| `track` | 1,245 | non-sealed surface 887; `tracktype=grade3+` 452; purpose-limited access 10 |
| `service` | 475 | purpose-limited access 310; special service subtype 131; closed-area geometry 34 |
| `corridor` | 488 | feature/nonroad review 488; purpose-limited access 2 |
| `services` | 57 | feature/nonroad review 57 |
| `rest_area` | 39 | feature/nonroad review 39 |
| `busway` | 12 | implied bus-only access review 12 |
| `planned` | 4 | not-yet-built highway review 4 |
| `raceway` | 50 | special-purpose access review 50 |
| `platform` | 29 | feature/nonroad review 29 |
| `bus_stop` | 33 | feature/nonroad review 33 |
| `elevator` | 89 | feature/nonroad review 89 |

The audit caps sampled way IDs at 1,000 per highway value. The table reports full candidate counts, not the number of sampled IDs. For `track` and `service`, multiple reason categories can apply to the same way. Do not sum the reason counts to infer unique candidate IDs.

### Restriction accounting from the same fresh source

The report's primary classification is mutually exclusive and reconciles the 6,941 source-PBF restriction relations:

| primary disposition | count |
|---|---:|
| compiled | 610 |
| outside graph | 4,524 |
| unsupported semantics | 1,018 |
| malformed | 770 |
| ambiguous | 0 |
| duplicate | 0 |
| filtered by profile | 19 |
| **total** | **6,941** |

The separate `reasons` / `dimensions` summaries are overlapping tag/member views, not replacement totals. In particular, do not substitute the broad `turnRestrictionsUnsupported` aggregate for the primary disposition table. Among the relation dimensions, 536 had via-way members, 300 had conditional tags, and 782 had missing or multiple members. This is a compiler-coverage gap to review separately from road-class filtering; it is not evidence that every such relation affects a route within the Chiba graph.

### Decision boundary

No highway class or access policy is changed by Run #158. The previous 181-rural-POI and 90-directed-IC OD gates remain required for any future candidate policy change. In particular, the measured `track` / `service` counts do not justify a global filter, and shared nodes around `rest_area`/facility outlines do not prove a legal physical entrance. Any next audit must tie candidate OSM way IDs to actual selected route edges, direction, snap candidates, and route before/after deltas.


## Reconstructed Run #153 rural POI case manifest (2026-12-21)

A stable destination manifest has now been reconstructed from the exact Run #153 package artifacts. The original historical 181-row input file/script was not present in the inspected diagnostics or docs, so this is explicitly a **deterministic reconstruction**, not a claim that the original source manifest itself was recovered.

### Provenance

- Source workflow: Run #153, ID `50295381526`, successful fresh source build.
- Source PBF: `kanto-261217.osm.pbf`, dated 2026-12-17; `freshSourceBuild=true`.
- Graph: 1,945,027 nodes; 4,173,293 directed edges; 90,734 POIs.
- Exact Run #153 `chiba-poi.json.gz` SHA-256: `aa4ee60523785ab294e405d2f82019545a60137a703cc8690c5c8bc1436b2ed4`.
- Exact Run #153 `chiba-routing.json.gz` SHA-256: `d483862bf1821a5f24ba9515e92dc60610ea6d4b0040e80ac2bf9758228bd0a8`.
- Offline package artifact ID: `17228668763`; diagnostics artifact ID: `17228913390`.

### Deterministic selection rule and recovered rows

The POI file contains 212 candidates in the three documented classes:
- `camp_site`: 55
- `viewpoint`: 79
- `farm`: 78

Each candidate was joined to its nearest graph node by scanning the exact Run #153 routing graph nodes and calculating geodesic distance. Selecting candidates with nearest-node distance **≤80m** yields exactly **181** rows:
- `camp_site`: 47
- `viewpoint`: 57
- `farm`: 77

The reconstructed fixture is `tests/fixtures/run153-rural-poi-181.csv`. It stores stable POI IDs, names, categories, coordinates, nearest Run #153 graph node IDs and snap distances. The representative examples agree with the historic notes:
- 坂月川: 9.914m (historic note: 9.9m).
- キャンピングヒルズ鴨川: 21.919m and 15.063m (historic note: 15–22m).
- 守谷SAやさい村: 19.557m.
- 佐原PA展望台: 29.230m.

A dedicated test verifies exactly 181 unique IDs, the 47/57/77 category split, every snap distance ≤80m, and the five representative values. GitHub Actions validates this fixture independently of any PBF rebuild.

### Important remaining gap: historical origin anchor

The historic notes say the 181-record sample was measured from **千葉駅**, but the exact origin coordinate / POI element / graph node used by the original run has not been recovered. The Run #138 golden fixture contains a Chiba Station reference coordinate (140.112, 35.613) and a 7.7m Run #138 snap, but that is a different PBF/graph snapshot and has not been proven to be the exact Run #153 rural-test origin. Do not silently reuse its node index or claim exact historical origin parity. Re-snap any chosen origin coordinate to the Run #153 graph and label it as a reconstructed origin until the original is found.

### Important remaining gap: 90 directed IC/JCT cases

The 90 directed non-self OD results are still documented only as an aggregate across ten motorway-junction anchors. The original exact ten anchor IDs/coordinates and the 90 per-pair case rows have not been located in the Run #153 package, diagnostics, or the reviewed route-quality document. The Run #138 golden OD fixture is a separate collection of representative candidate pairs and uses a different source snapshot; it is not a substitute for the 90-case IC/JCT matrix. Do not copy Run #138 node indices into Run #153 or invent the missing three anchors. Any candidate route suite must mark the 181 destinations as reconstructed and the 90-OD set as pending exact anchor recovery.
