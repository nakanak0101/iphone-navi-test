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


## Run #155 measured effective-access and joint-tag results

Run #155 completed successfully with a fresh build from the same 2026-12-17 `kanto-261217.osm.pbf` snapshot. The new diagnostics apply the exact current access precedence `motorcar → motor_vehicle → vehicle → access` and report both the selected value and the helper decision. This is diagnostic accounting only.

### Chiba `track`: 67,192 retained ways

- 67,146 (99.9315%) have no non-empty explicit access key and are classified `allowed_no_explicit_access`.
- The other 46 are explicitly allowed by the current helper: `motor_vehicle=yes` 27, `motor_vehicle=destination` 6, `motorcar=yes` 5, `access=destination` 3, `access=permissive` 2, `access=yes` 2, and `motor_vehicle=customers` 1.
- No Chiba-retained track way is classified as rejected or conditional-key-present in this effective-access table.
- The largest joint buckets are 47,162 ways with missing `tracktype` + missing `surface` + no explicit access, and 16,336 with `tracktype=grade1` + missing `surface` + no explicit access.
- Surface remains missing on 64,127 / 67,192 ways (95.438%); tracktype remains missing on 49,352 / 67,192 (73.449%).

The `allowed_no_explicit_access` label means only that the current generic helper defaults to allowed when no explicit access key is present. It is not proof of public rights, all-weather passability, or passenger-car suitability. These figures do not support a global track policy.

### Chiba `service`: 177,101 retained ways

- 176,441 (99.6274%) have no non-empty explicit access key and are classified `allowed_no_explicit_access`.
- The other 660 are explicitly allowed by the current helper. The largest groups are `access=customers` 166, `motor_vehicle=permissive` 134, `access=destination` 96, `access=permissive` 89, `motor_vehicle=yes` 38, `access=yes` 37, and `motor_vehicle=destination` 35.
- No Chiba-retained service way is classified as rejected or conditional-key-present in this table.
- Surface is missing on 162,107 / 177,101 ways (91.534%); subtype is missing on 65,901 / 177,101 (37.211%).

This supports preserving the service network while separately designing route-purpose handling for customer/destination/delivery access. It does not justify treating every service way as an unrestricted public through-road.

### Stronger narrow candidates confirmed by Run #155

| Candidate | Chiba retained | Current helper result | Emitted edges | Review priority |
|---|---:|---|---:|---|
| `busway` | 12 | 12/12 `allowed_no_explicit_access` | 1 | High: OSM's implied bus-only access restriction is not represented by explicit tags |
| `planned` | 4 | 4/4 `allowed_no_explicit_access` | 52 | High: verify proposed/not-yet-built feature treatment |
| `services` | 57 | 57/57 `allowed_no_explicit_access` | 1,744 | High: all are closed facility feature ways |
| `rest_area` | 39 | 39/39 `allowed_no_explicit_access` | 710 | High: all are closed facility feature ways |
| `platform` | 29 | 29/29 `allowed_no_explicit_access` | 296 | High: passenger boarding feature |
| `corridor` | 488 | 473 no explicit; 15 explicit allowed | 438 | High: indoor hallway feature |
| `elevator` | 89 | 83 no explicit; 6 explicit allowed | 80 | High: lift feature |
| `raceway` | 50 | 50/50 `allowed_no_explicit_access` | 3,056 | Review: public car access cannot be inferred |
| `track` | 67,192 | 67,146 no explicit; 46 explicit allowed | 637,501 | Preserve pending per-way road-quality and route-path evidence |
| `service` | 177,101 | 176,441 no explicit; 660 explicit allowed | 719,637 | Preserve; design route-purpose semantics separately |

Run #155 diagnostics contain class-level counts but do not export exact OSM way IDs / coordinates for every candidate. Exact way-level sampling and route-path membership must be a follow-up before implementation. The busway way `399566749` remains the one known emitted edge from the earlier exact edge audit; do not infer that all 12 regional busway ways emitted edges.

### Interpretation

The Run #155 values establish that a large share of the accepted graph is accepted because no explicit access tag is present. A highway-aware implied-access/profile layer is therefore a better narrow target than a global tag filter. For feature-only classes, the right design is to keep feature/POI geometry but avoid treating its outline as a drivable road. For `track` / `service`, retain edges until road quality, purpose and actual path use can be assessed by way ID.

No production filter, `ALLOWED` set, `access_allowed()`, speed, schemaVersion 3 edge record, POI schema, route engine or CSR default changed in Run #155.


### Purpose-limited access values inside the current Chiba graph

The Run #155 joint tuples also reveal a route-purpose issue that should be handled separately from road-surface classification.

- Regional `track`: 10 retained ways have selected effective access `destination` (9) or `customers` (1).
- Regional `service`: 310 retained ways have selected effective access `destination` (137), `customers` (171), or `delivery` (2).
- Combined: 320 retained ways whose selected effective access is purpose-limited but is currently included in the helper's `ALLOWED` set.

These 320 are not candidates for blind deletion. A destination/customer/delivery road can be valid when the route actually serves the destination or delivery purpose. The concern is unrestricted through-routing. A route-state / terminal-access model should allow a route to enter the relevant restricted component when it terminates there, while preventing it from using that component as a shortcut between unrelated public-road endpoints. The existing `ACCESS_PURPOSE_ROUTING_DESIGN.md` describes the state-model boundary; the Run #155 counts now quantify its Chiba track/service scope.

The counts are based on the selected key after the current precedence `motorcar → motor_vehicle → vehicle → access`, not raw key marginals. They therefore avoid double-counting a generic `access=destination` when a more-specific selected key overrides it.


## Run #156 validation boundary — no fresh way-level measurements yet

Run #156 (workflow ID `50312365750`) completed successfully and verified the new way-candidate patcher, tests, static checks, and package/runtime validation. However, its `dataSnapshot` explicitly reports:

- `freshSourceBuild=false`;
- source PBF `kanto-261214.osm.pbf`, dated 2026-12-14;
- reused source workflow run `49574384831`;
- the Geofabrik source host was unreachable, so a previously verified package snapshot was used.

The Run #156 package therefore has 1,944,936 nodes, 4,173,198 directed edges and 90,715 POIs, rather than Run #155's 1,945,027 / 4,173,293 / 90,734. The diagnostics artifact does not contain `regionalWayCandidateAudit` values. **Do not treat Run #156 as a fresh way-ID extraction or as a new OSM road measurement.**

What Run #156 does prove:
- the new builder patch applies twice and is idempotent;
- the synthetic way-ID / bbox / reason-code tests pass;
- the full workflow can package and validate without changing routing semantics.

The way-ID output must be populated by a later run with `freshSourceBuild=true` against the dated Chiba/Kanto PBF. The candidate report is designed to state the source scope and sample truncation explicitly.
