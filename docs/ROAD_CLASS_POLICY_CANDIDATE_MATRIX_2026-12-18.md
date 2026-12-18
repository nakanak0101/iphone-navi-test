# Evidence-Based Road-Class Candidate Matrix (2026-12-18)

## Scope and safety boundary

This is a policy-review artifact only. No production road filter, access precedence, speed table, schemaVersion 3 edge record, graph topology, POI index, or PWA runtime behavior is changed here.

The current candidate graph must remain the baseline until the before/after IC/JCT and rural-POI suites are rerun.

## Chiba measurements from Run #153

The run used a fresh build from `kanto-261217.osm.pbf` (dated 2026-12-17). It produced 1,945,027 nodes, 4,173,293 directed edges, 90,734 POIs, and 620,515 retained Chiba-region highway ways. The per-highway tag and geometry dimensions reconciled with zero discrepancies.

| highway | Retained ways | Directed edges | Evidence / issue |
|---|---:|---:|---|
| track | 67,192 | 637,501 | 95.438% missing `surface`; 73.449% missing `tracktype` |
| service | 177,101 | 719,637 | 91.534% missing `surface`; subtype missing on 37.21% |
| services | 57 | 1,744 | all 57 are closed ways; facility boundary may be compiled as a road loop |
| rest_area | 39 | 710 | all 39 are closed ways; facility boundary may be compiled as a road loop |
| platform | 29 | 296 | passenger boarding feature, not a normal public car road |
| corridor | 488 | 438 | indoor hallway feature |
| elevator | 89 | 80 | vertical/inclined lift feature |
| raceway | 50 | 3,056 | public-car access must not be assumed |
| busway | 12 | 1 | dedicated bus-only roadway; OSM implies access=no for ordinary motorists |
| planned | 4 | 52 | not-yet-built / proposed infrastructure |
| yes | 2 | 8 | unknown / non-standard highway value |

These class counts are not a general permission list. They describe what the current builder emitted or retained.

## Evidence-backed candidate decisions

### A. Facility-only geometry: `services` and `rest_area`

Run #153 retained 57 `services` and 39 `rest_area` closed ways. The archived builder source shows that the way compiler walks consecutive node pairs and emits both directions for ordinary two-way ways; it does not branch on `area=yes` or distinguish these feature polygons from linear roads. This is consistent with the 1,744 + 710 directed edges in the Chiba package.

Candidate design:
- preserve the facility as a POI / display feature;
- do not treat its polygon perimeter as a general passenger-car road;
- keep separately mapped `motorway_link` / `*_link` entrances and valid internal `highway=service` roads;
- route a facility destination through a verified entrance candidate, not the representative point snapped to a nearby perimeter segment.

Do not apply a blanket class deletion until all affected POIs have an entrance-aware replacement and all Before/After tests pass.

### B. Implied mode restriction: `busway`

Run #153 retained 12 busway ways; only one produced an edge. Exact edge:
- way 399566749;
- node 4022976575 → 4022976574;
- 40.280 m, one-way;
- stored speed 25 km/h;
- endpoints connect to tertiary road sequences.

Removing only this edge in an in-memory endpoint-pair test left an alternative path: 53.359424 m versus 40.280145 m, a +13.079280 m local distance delta. The reverse direction had no busway reverse edge. This is a local test, not evidence that a production OD uses the edge.

OSM defines `highway=busway` as dedicated bus infrastructure and implies `access=no` for ordinary motorists. The builder's generic access helper only checks explicit access keys, so a way with no access keys can currently be accepted. A narrow implied-access rule is a high-confidence candidate, provided it is tested independently and does not remove a separately tagged public road.

### C. Other feature / non-road classes

`platform`, `corridor`, `elevator`, `bus_stop`, and `crossing` should be preserved for map/search/transit use but should not become general car through-edges merely because they carry a `highway` key. `planned/proposed` should not be treated as an open road. `yes` and unknown future values need a deliberate fail-closed profile decision rather than silently inheriting a 25 km/h speed fallback. `raceway` needs explicit profile/public-access review.

This is a candidate classification, not an applied allowlist.

### D. Keep `track` and `service` while gathering stronger evidence

Do not delete either class globally:
- `track` accounts for 637,501 directed edges. The Run #149 rural POI sensitivity test lost 14 previously reachable destinations when all track edges were removed.
- `service` accounts for 719,637 directed edges and includes alleys, parking aisles, driveways and local access roads.

Run #155 adds per-way `tracktype × surface × effective access` and `service subtype × surface × effective access` counts. These should identify candidates, but low tag coverage means missing tags must remain their own explicit category; missing metadata is not proof of either public access or non-drivability.

## Access-purpose caution

The current `routing_rules.py` `ALLOWED` set includes `destination`, `delivery`, and `customers`. The helper therefore treats these as ordinary allowed edge access when they are the selected effective value. That is not equivalent to proving that every route through the way has an allowed purpose.

Do not silently change these values as part of a highway-class patch. A purpose-aware design needs an origin/goal-aware route state and must handle restricted components whose internal roads omit repeated access tags. This remains a separate routing-design task.

## Required tests before any candidate is implemented

1. Unit fixtures for each class and implied-access rule, including explicit mode-specific overrides and conditional access.
2. Closed facility geometry remains searchable/displayable but emits no perimeter car edge.
3. Separately mapped entrance and internal service roads remain connected in the correct direction.
4. One-way and via-node turn restrictions remain respected.
5. Before/After all 90 directed IC/JCT ODs and 181 rural POIs; report each changed path and way ID.
6. Verify zero paths use the rejected facility-feature way IDs while facility destinations remain reachable through a valid entrance.
7. Confirm schemaVersion 3 compatibility, existing JSON.gz route behavior, and package/graph reconciliation.

## Status

Measurement and design only. No production filter, access policy, speed, edge schema, POI schema, or CSR default changed. The Run #155 effective-access build is still the source of the next measured joint-tag result; this document does not invent those values.
