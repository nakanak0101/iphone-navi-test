# Run #153: Chiba Regional Highway / Surface / Access Cross-Tab Audit

## Build provenance and verified artifacts

- Workflow Run #153: `50295381526`; result: success.
- Source extract: `kanto-261217.osm.pbf`, dated 2026-12-17.
- `freshSourceBuild=true`; the steps that download/reuse the last package fixture were skipped. This is a fresh download/build of the same dated PBF snapshot used in Run #149, **not a newer PBF date**.
- Source URL: https://download.geofabrik.de/asia/japan/kanto/kanto-261217.osm.pbf
- Chiba graph: 1,945,027 nodes, 4,173,293 directed edges, 90,734 POIs.
- PBF-wide highway-tagged ways: 2,457,003 over 44 `highway` values.
- Chiba regional retained ways: 620,515; non-zero directed edge totals reconcile to 4,173,293.
- The new per-highway cross-tab CI step passed. The source and regional reconciliation checks report zero discrepancies.

Run #153 artifacts:
- Offline package: 188,240,462 bytes; SHA-256 `7d0d078b7c69f549ea5a8199b096665e07629e0bf2aa1ce58280ef9c72f1ec14`.
- Build diagnostics: 26,883 bytes; SHA-256 `eefa14212952cae48a233d4773c341ebdf44f8e93ff67d4b39821f2baa69dc04`.
- Experimental CSR archive: 39,795,131 bytes; SHA-256 `3fbf20351e0740f28d4649eff15573036411f24a84e66eddb0b9b667d16f5632`.
- CSR binary inside archive: 98,468,918 bytes; SHA-256 `c3252e5d7f9f3e221b1d4ca1837c388ecb59bf881cdafbd3bf25f357cec88805`.
- Routing gzip: 77,330,834 bytes; SHA-256 `d483862bf1821a5f24ba9515e92dc60610ea6d4b0040e80ac2bf9758228bd0a8`.
- PMTiles: 99,001,018 bytes; SHA-256 `3c37a7e8085256e31480f91c431722d3a6e812e27cb89a85f95b0adaa09c8c74`.
- Routing payload decompressed file size: 937,743,371 bytes. This is a streamed file-size measurement, not JavaScript heap or iPhone/WebKit RAM.
- POI gzip: 4,811,538 bytes / 29,449,657 decompressed bytes.
- Address gzip: 502,472 bytes / 2,867,028 decompressed bytes.

The Run #153 CSR binary SHA-256 and PMTiles SHA-256 are identical to Run #149. A streaming byte comparison of the two uncompressed routing JSON payloads found the first difference only in the final metadata tail at offset 937,665,967; the Run #153 payload is 76,956 bytes longer. The nodes, directed edges and turn-restriction content preceding that tail remain byte-identical. The added payload tail carries the expanded diagnostics; it does not alter the CSR graph arrays.

The build report places the new fields under `highwayClassAccounting`:
- `sourcePbfTagDimensionsByHighway[highway][tag][value]` — source PBF-wide marginals;
- `regionalTagDimensionsByHighway[highway][tag][value]` — Chiba retained-way marginals;
- `regionalGeometryDimensionsByHighway[highway]` — Chiba retained-way closed/area dimensions.

## Reconciliation

| Scope | Highway classes | Ways per class | Result |
|---|---:|---|---|
| Entire Kanto source PBF | 44 | Every tracked tag dimension sums to that class's source-way count | PASS |
| Chiba regional retained set | 29 | Every tracked tag dimension sums to that class's retained-way count | PASS |
| Chiba regional geometry | 29 | `closedWay`, `areaTag`, and `closedWayByAreaTag` each sum to retained ways | PASS |

There were zero reconciliation issues. The PBF-wide and Chiba regional totals are separate scopes and must not be added together.

## Chiba `highway=track`

- Regional retained ways: 67,192.
- Directed edges emitted: 637,501.
- Retained ways with zero emitted edges: 17,438.
- 9.488 directed edges per retained way on average (this is a way-to-edge build statistic, not a routing-quality score).

| Tag dimension | Explicitly tagged ways | Missing tag | Coverage |
|---|---:|---:|---:|
| `tracktype` | 17,840 | 49,352 | 26.551% |
| `surface` | 3,065 | 64,127 | 4.562% |
| `smoothness` | 116 | 67,076 | 0.173% |
| `access` | 9 | 67,183 | 0.013% |
| `motor_vehicle` | 34 | 67,158 | 0.051% |
| `motorcar` | 5 | 67,187 | 0.007% |

Observed `tracktype` values:

| Value | Ways |
|---|---:|
| grade1 | 17,057 |
| grade2 | 331 |
| grade3 | 211 |
| grade4 | 140 |
| grade5 | 101 |

Observed `surface` values (all known values are sparse):

| Value | Ways |
|---|---:|
| asphalt | 1,135 |
| paved | 891 |
| unpaved | 310 |
| ground | 244 |
| gravel | 170 |
| concrete | 75 |
| compacted | 73 |
| dirt | 70 |
| grass | 37 |
| wood | 25 |
| fine_gravel | 20 |
| mud | 4 |
| pebblestone | 3 |
| earth | 2 |
| paving_stones | 2 |
| ww | 2 |
| metal_grid | 1 |
| steel | 1 |

The exact marginals for `access`, `motor_vehicle`, and `motorcar` are:
- `access`: customers 1, destination 3, permissive 2, yes 3;
- `motor_vehicle`: customers 1, destination 6, yes 27;
- `motorcar`: yes 5.

These are tag-key marginals, **not intersections**. They do not reveal how many same-way records have `tracktype=grade4` and `surface=gravel`, or which explicit mode-specific key overrides a generic access value. They also do not describe the 49,352 ways without a `tracktype` value or the 64,127 ways without a `surface` value.

**Implication:** a large majority of the regional track graph has no recorded tracktype, surface, or mode-specific access tag. It is not safe to infer that all track ways are good or bad from these fields. Keep the existing graph intact while gathering targeted joint-tag and route-path evidence. The Run #149 OD simulation showed removing all track edges would make 14 of 181 sampled rural POIs unreachable; this cross-tab does not overturn that result.

## Chiba `highway=service`

- Regional retained ways: 177,101.
- Directed edges emitted: 719,637.
- Retained ways with zero emitted edges: 69,667.

| Tag dimension | Explicitly tagged ways | Missing tag | Coverage |
|---|---:|---:|---:|
| `service` subtype | 111,200 | 65,901 | 62.789% |
| `surface` | 14,994 | 162,107 | 8.466% |
| `access` | 563 | 176,538 | 0.318% |
| `motor_vehicle` | 231 | 176,870 | 0.130% |
| `motorcar` | 37 | 177,064 | 0.021% |
| `smoothness` | 233 | 176,868 | 0.132% |

Largest observed `service` subtypes:

| Value | Ways |
|---|---:|
| alley | 77,523 |
| parking_aisle | 23,119 |
| driveway | 10,420 |
| (missing) | 65,901 |
| drive-through | 111 |
| emergency_access | 7 |
| slipway | 5 |
| busstop | 4 |
| bus | 2 |
| 管理用通路 | 2 |

Largest observed `surface` values:
- asphalt 7,667; paved 6,328; unpaved 298; gravel 200; concrete 158; paving_stones 157; ground 67; compacted 30; fine_gravel 27; dirt 17.

Observed generic `access` values:
- customers 166; private 109; destination 99; permissive 89; yes 53; no 45; delivery 1; permit 1.

Observed mode-specific access marginals:
- `motor_vehicle`: permissive 134; yes 38; destination 35; designated 19; customers 5.
- `motorcar`: yes 14; permissive 9; designated 7; destination 6; delivery 1.

Some retained service ways have generic `access=no` or `private` while the builder also examines more-specific mode keys. Without the joint tags on each way, the marginals cannot tell which specific key allowed a way through the current precedence rule. Do not classify these 45 `no` ways as a confirmed filter bug without checking the exact per-way tags.

## Facility area features

| Class | Regional retained ways | Closed ways | `area=yes` | Area tag missing | Directed edges | Zero-edge ways |
|---|---:|---:|---:|---:|---:|---:|
| `services` | 57 | 57 | 32 | 25 | 1,744 | 11 |
| `rest_area` | 39 | 39 | 22 | 17 | 710 | 21 |

All 96 regional `services/rest_area` records are closed ways. The absence of `area=yes` on 42 of them does not make them open road segments: geometry is still closed. The PA/SA perimeter path issue found in Run #149 therefore remains a live endpoint-snapping concern. Preserve facility POIs and verified entrances separately; do not delete the entire class without checking access roads and OD outcomes.

Other class-level candidates that deserve targeted review (not automatic deletion):

| highway | Retained ways | Directed edges | Zero-edge ways | Notable regional tags/geometry |
|---|---:|---:|---:|---|
| `platform` | 29 | 296 | 12 | 26 closed; 12 `area=yes`; only 1 surface tag |
| `corridor` | 488 | 438 | 380 | 185 `indoor=yes`; 131 `indoor=footway`; 15 access tags |
| `elevator` | 89 | 80 | 80 | 88 closed; 13 `area=yes`; 6 generic `access=yes` |
| `raceway` | 50 | 3,056 | 11 | 22 closed; 3 `area=yes`; 18 surface tags |
| `busway` | 12 | 1 | 11 | all 12 have `oneway=yes`; 2 surface tags |
| `planned` | 4 | 52 | 0 | all open; no surface/access/tracktype tags |
| `yes` | 2 | 8 | 1 | both closed; one `area=yes` |

These classes demonstrate why the existing exclusion-only highway gate can admit values that need review for ordinary passenger-car navigation. The counts do not by themselves establish legal access or physical drivability. Do not convert this table into a new allowlist without checking the source ways and their path usage.

## What this diagnostic does not answer

1. **No joint tag intersections.** For example, the current cross-tab cannot directly count track ways that are simultaneously `grade4 + gravel + motorcar=destination`. It records each key independently.
2. **No effective access value per way.** Correctly calculating the selected value requires applying the exact priority `motorcar → motor_vehicle → vehicle → access` to each way's original tags, not summing separate marginals.
3. **No vehicle-entrance connectivity.** Closed-area features and POI representative-point snapping still need source-way/entrance analysis.
4. **No turn-aware or traffic-aware routing.** The existing OD and CSR graph diagnostics do not apply all via-way/conditional restrictions or traffic.
5. **No iPhone memory measurement.** The 937,743,371-byte uncompressed routing size is not Safari heap or device RAM.

## Recommended next parallel work

1. Keep the production graph, schemaVersion 3 route engine, and current highway inclusion unchanged.
2. Add a **narrow joint-tag diagnostic only** for `tracktype × surface × effective access` on `track`, and `service subtype × surface × effective access` on `service`; do not build an unbounded Cartesian product of all OSM tags.
3. Export exact way IDs for high-risk retained classes (`planned`, `busway`, `corridor`, `platform`, `elevator`, `raceway`) and inspect a bounded sample against source geometry and connected roads.
4. Add route-path composition reporting to OD tests: way IDs, highway classes, snap distances, turn-restriction application status, and whether a facility endpoint used a verified entrance.
5. Preserve the existing Run #149 package/CSR/OD fixture as the Before baseline; record all Before/After edge counts, reachable POIs, route distances, fastest-edge costs, package size, and payload size for any proposed behavior change.

## Decision

This run completes the first measurement-only source/regional cross-tab. It confirms severe tag-coverage gaps on `track` and `service`, and confirms all regional `services/rest_area` records are closed ways. It **does not justify a global filter change**. The next safe decision requires joint-tag semantics and exact way-level route-path review.


## Speed-table coverage for retained regional edge classes

The exact `routing_rules.py` speed table has explicit highway defaults for motorway/link, trunk/link, primary/link, secondary/link, tertiary/link, unclassified, residential, living_street, service, and road. It has no dedicated class default for `track`, `raceway`, `services`, `rest_area`, `corridor`, `platform`, `bus_stop`, `elevator`, `planned`, `busway`, or the rare `yes` / link classes.

The helper first uses a direction-specific or generic `maxspeed` tag; when that is absent, it uses the highway table; if the class is not in the table, it falls back to 25 km/h. Therefore a missing class default is a potential fallback exposure, not proof that every edge in that class receives 25 km/h (an explicit `maxspeed` can override it).

| highway class absent from the SPEED table | Directed edges | Observed stored speed values (km/h) |
|---|---:|---|
| track | 637,501 | 25: 637,391; 20: 110 |
| raceway | 3,056 | 25: 2,951; 10: 20; 40: 85 |
| services | 1,744 | 25: 1,744 |
| rest_area | 710 | 25: 710 |
| corridor | 438 | 25: 438 |
| platform | 296 | 25: 296 |
| bus_stop | 166 | 25: 166 |
| elevator | 80 | 25: 80 |
| planned | 52 | 25: 52 |
| unclassified_link | 8 | 25: 8 |
| yes | 8 | 25: 8 |
| residential_link | 6 | 25: 6 |
| crossing | 2 | 25: 2 |
| busway | 1 | 25: 1 |
| **Total** | **644,068** | **15.433% of the 4,173,293-edge graph** |

The speed values above were scanned from the Run #149 schemaVersion 3 edge records. Run #153's CSR binary is byte-identical to Run #149, so its edge array and stored speeds are identical.

The edge format stores the resolved numeric speed but not its source (`maxspeed` tag vs highway default vs 25 km/h fallback). A future measurement-only extension should count:
- `maxspeed`, `maxspeed:forward`, `maxspeed:backward` (and confirm the builder's direction key use);
- speed source: explicit direction-specific maxspeed, explicit generic maxspeed, highway-class default, or final fallback;
- resolved speed histogram by highway class and regional retention scope.

Until that report exists, do not label all 644,068 edges as fallback-speed edges. The count means only that their highway class has no explicit entry in the current SPEED table. No speed limit or routing cost was changed by this audit.


## OSM tagging semantics: facility polygons are not their access roads

The source geometry findings now have an explicit mapping-specification cross-check:

### `highway=services`

OpenStreetMap describes `highway=services` as the service-area facility where drivers leave a road to refuel, rest or eat. Its mapping guidance says to draw an **area** (or a node if an area cannot be mapped); it identifies the junction/access way from the main road as `highway=motorway_link`, and uses `highway=service` for roads within the service area. The OSM routing-tags guide explicitly states that `highway=services` does not represent a road. Sources:
- OSM Tag:highway=services: https://wiki.openstreetmap.org/wiki/Tag:highway=services
- OSM OSM tags for routing: https://wiki.openstreetmap.org/wiki/OSM_tags_for_routing

This matters because Run #153 retained 57 regional `highway=services` ways and emitted 1,744 directed edges from them; every one of the 57 source ways was geometrically closed. The 32 with `area=yes` and the 25 without it should not be blindly treated as 57 ordinary road rings. The facility feature is not the link road. The exact semantics of the 25 missing-`area` records should be checked at the source PBF / OSM element level, but the `highway=services` tag itself is not a routing road class.

### `highway=rest_area`

OpenStreetMap describes `highway=rest_area` as a place along a road where drivers stop to rest, and says to map it as a node or draw the area. Its mapping guidance separately maps the junction from the highway with `highway=*_link`, and roads inside the site (where relevant) with `highway=service`. Sources:
- OSM Tag:highway=rest_area: https://wiki.openstreetmap.org/wiki/Tag:highway=rest_area
- Japanese OSM rest-area tagging guidance: https://wiki.openstreetmap.org/wiki/JA:Tag:highway=rest_area

Run #153 retained 39 regional `rest_area` ways, all 39 geometrically closed, and compiled 710 directed edges from them. The 22 with `area=yes` and 17 without it all need to be treated as rest-area feature geometry, not assumed to be a car-access ring. The access link and any internal vehicle roads are separate mapped features.

### Direct consequence for this router

The Run #149 shortest path from 千葉北IC to 佐倉IC traversed one edge on `rest_area` way `444687410` (酒々井PA 下り) and then an 11-edge `track` chain. Public facility information identifies 酒々井PA 下り as a rest area on the outbound Higashi-Kanto Expressway and only for that carriageway:
- NEXCO East official facility page: https://www.driveplaza.com/sapa/1120/1120046/2/shisetsu_service.html
- Rest Areas Japan (directional facility listing): https://restareasjapan.com/ja/chiba/shisui-pa-outbound/
- OSM feature: https://mapcarta.com/W444687410

The path has no violation among the 610 compiled via-node turn restrictions. Given the OSM feature semantics above, this is a strong, source-backed false-road-edge candidate: the service/rest-area polygon perimeter was converted into a routable line and used as a connector, even though the actual road-to-facility access is represented separately. The absence of a compiled turn-rule violation does not make the facility boundary a road.

### Recommended narrow production correction (not applied)

This is now a higher-confidence candidate than a global track/service filter:
1. Exclude closed feature ways whose highway tag is `services` or `rest_area` from the general road-edge compiler, while retaining them in the facility / POI geometry index.
2. Keep mapped `motorway_link` / `*_link` access roads and internal `highway=service` vehicle roads, subject to the normal one-way, barrier and access-profile checks.
3. Preserve POI search/display at its area representative point, but add explicit route-access candidates linked to verified entrance roads. Do not snap the facility's centroid or perimeter to the nearest edge.
4. Add fixtures where the PA/SA is connected only from its legal carriageway, including outbound/inbound separation, and where internal parking aisles are available only from the correct entrance.
5. Before production change, run Before/After over all 90 directed IC/JCT ODs and the 181 rural POI ODs, including route-way composition, reachable endpoints, total distance/time, graph nodes/edges, gzip bytes, and CSR structure. Preserve legitimate POI navigation to the facility via an entrance candidate.

No production code change or edge deletion has been applied. This section records a standards-based candidate for a narrowly scoped fix; the exact OSM source element representation and regional entrance connectivity must still be verified before implementation.


## Distinguish `track` and `service` roads from facility-only classes

The OSM semantics support a different treatment for these four classes; they should not be lumped together:

| Class | OSM feature meaning | Routing implication |
|---|---|---|
| `highway=services` | A service-area facility, mapped as an area or node; the tag itself does not represent a road | Do not compile the facility polygon/perimeter as a general road edge; map the access link and internal road separately |
| `highway=rest_area` | A rest-area facility, mapped as an area or node; its junction/access road is a separate `*_link` | Do not use the facility boundary as a road connector; preserve the feature for POI/search |
| `highway=track` | A minor land-access road used mainly for agriculture, forestry, recreation, etc.; not a surface-quality tag | It can be a real four-wheeled-vehicle road, but does not imply suitability for an ordinary passenger car. Surface, tracktype, smoothness and explicit access are needed to assess it |
| `highway=service` | A road used for access to buildings, parking, service stations, campsites, business estates, etc.; may be local/private/customer-only | Keep valid access roads, but apply access-purpose restrictions and avoid treating every service way as a public through-road |

References:
- OSM routing tags: `highway=services` explicitly does not represent a road: https://wiki.openstreetmap.org/wiki/OSM_tags_for_routing
- OSM services mapping: map the facility as an area/node; the motorway junction uses `motorway_link`, and roads within it use `highway=service`: https://wiki.openstreetmap.org/wiki/Tag:highway=services
- OSM rest-area mapping: the feature is a node/area; the main-road access uses a `*_link` and internal vehicle roads use `highway=service`: https://wiki.openstreetmap.org/wiki/Tag:highway=rest_area
- OSM track semantics: `highway=track` describes road purpose rather than surface quality; it only implies enough width for a typical four-wheeled vehicle, and some tracks require high clearance/off-road vehicles: https://wiki.openstreetmap.org/wiki/Tag:highway=track
- OSM service road semantics: service ways are local-access roads and may be inaccessible to the general public: https://wiki.openstreetmap.org/wiki/Service_road

This is consistent with the Run #153 measurements:
- All 96 regional `services/rest_area` feature ways are closed and their current graph edge records originate from the feature geometry.
- `track` and `service` form over 1.35 million directed edges and are frequently used as genuine local connectors. Their metadata coverage is sparse, so a global removal would damage reachability and local access.
- The next safe candidate is therefore asymmetric: exclude facility-only `services/rest_area` geometries from the general road graph while preserving the facility POI and separately mapped access roads; keep `track/service` pending per-way effective-access and road-quality diagnostics.


### Exact builder behavior explains the perimeter-ring routing

The archived Run #155 builder source was inspected directly:
- `Collector.way()` retains any highway class not in the current exclusion set, including `services` and `rest_area`.
- It counts closed-way and `area` metadata for diagnostics, but those values do not gate way retention.
- `compile_way_segments()` iterates every consecutive pair in the way's node list (`zip(kept, kept[1:])`) and emits directed edges along those pairs. If the first and last node are the same, it emits the closing perimeter segment as well. It does not test `area=yes` or distinguish an area feature from a linear road.
- For two-way records, it emits both directions along every segment. For a closed facility polygon, that makes the whole boundary a bidirectional loop in the routing graph.

This exactly accounts for how the `services/rest_area` rings enter the graph. It also exposes a separate limitation for the 34 `highway=service + area=yes` regional features: the builder treats them as their closed boundary polyline, not as a filled driveable surface or a network of parking aisles. Those 34 should be investigated individually; an `area=yes` tag alone is not enough to choose between excluding the perimeter, preserving an area representation, or relying on separately mapped internal roads.

Conversely, the 18 closed `highway=track` ways have no `area` tag. OSM's service-road guidance notes that a closed `highway=service` polygon without area tagging can represent a linear circular way; the same geometry principle means that closedness alone should not be used to delete a legitimate loop road. The critical distinction is the OSM feature meaning plus area semantics, not simply "first node equals last node."

This source audit is code-path evidence. It does not mean that all closed `service` ways are wrong, or that all area polygons can be excluded. No builder or runtime code was changed.


## Additional OSM semantics for non-car highway classes admitted by the current exclusion gate

The source/regional counters identify several values that are not ordinary public passenger-car roads. The OSM tag definitions make their intended use explicit:

| highway value | OSM meaning | Run #153 Chiba retained ways / emitted edges | Default passenger-car assessment |
|---|---|---:|---|
| `busway` | Dedicated, separate roadway for public transport buses; OSM says it is not meant for motorists and implies `access=no`, `bus=designated` | 12 / 1 | **Reject by default.** The current helper misses the tag's implied access restriction when explicit `access` keys are absent. |
| `corridor` | Hallway inside a building; indoor pedestrian connectivity | 488 / 438 | **Reject from car routing.** Not a vehicle road, regardless of an explicit indoor map connection. |
| `elevator` | Vertical/inclined lift for passenger/freight movement between floor levels; usually node or area, an inclined lift may be a way | 89 / 80 | **Reject from car routing.** A car cannot follow a vertical passenger/freight elevator. |
| `platform` | Bus/tram boarding platform or platform outline | 29 / 296 | **Reject from car routing.** It is a passenger boarding feature, not a public vehicle carriageway. |
| `planned` / `proposed` | Road scheduled to be built, with construction not yet started | 4 / 52 | **Reject until built/open.** A planned alignment is not currently traversable. |
| `raceway` | Course/track for motor racing | 50 / 3,056 | **Do not assume public access.** Require explicit public-car access or an explicitly selected special-purpose profile. |
| `bus_stop` | Bus stopping/boarding feature | 33 / 166 | **Reject from car through-routing.** Preserve for search/display or transit UI. |
| `crossing` | Crossing feature, typically pedestrian context | 1 / 2 | **Reject from car through-routing** unless separately represented by a normal road way. |
| `yes` | Not a recognized functional highway class for passenger-car routing | 2 / 8 | **Fail closed as unknown.** Do not assign a generic speed and assume it is a road. |

References:
- `highway=busway`: dedicated bus-only roadway; implies `access=no` and `bus=designated`: https://wiki.openstreetmap.org/wiki/Tag:highway=busway
- `highway=corridor`: an indoor hallway: https://wiki.openstreetmap.org/wiki/Tag:highway=corridor
- `highway=elevator`: vertical/inclined lift between pathway levels: https://wiki.openstreetmap.org/wiki/Tag:highway=elevator
- `highway=platform`: boarding platform at bus/tram stops or stations: https://wiki.openstreetmap.org/wiki/Tag:highway=platform
- `highway=planned` redirects to `highway=proposed`, a road to be built but not yet under construction: https://wiki.openstreetmap.org/wiki/Tag:highway%3Dplanned
- `highway=raceway` is a course/track for motor racing: https://wiki.openstreetmap.org/wiki/Tag:highway%3Draceway
- OSM map features distinguishes roads from bus stops, platforms and crossings: https://wiki.openstreetmap.org/wiki/Map_features

### Confirmed implicit-access gap for `busway`

All 12 Chiba-retained `highway=busway` ways have:
- `oneway=yes`: 12/12;
- `access`: missing 12/12;
- `vehicle`, `motor_vehicle`, `motorcar`: missing 12/12;
- `surface`: missing 10, paved 2;
- 1 directed edge emitted, 11 ways retained with zero edge output.

The current `access_allowed()` function returns true when none of the explicit access keys is present (unless a conditional key is present). That default conflicts with the OSM `highway=busway` definition, which carries an implied `access=no` for non-bus traffic. Since the builder's access helper only sees explicit tag keys and does not apply highway-specific implied access defaults, the one emitted edge is a confirmed candidate false inclusion for the default passenger-car profile. It is not necessary to know the edge's exact route usage to classify it as an invalid default-car edge under this OSM tag definition.

### Policy split for the next allowlist review

The data suggests a more rigorous profile boundary:
1. **Feature / non-road values** (`services`, `rest_area`, `platform`, `corridor`, `elevator`, `bus_stop`, `crossing`): preserve as POI/indoor/transit features; do not compile as general passenger-car road edges.
2. **Explicitly mode-restricted infrastructure** (`busway`): apply implied OSM access defaults and reject from the normal car profile.
3. **Not-yet-built infrastructure** (`planned/proposed`): reject until actual construction/open status is represented by a current road way.
4. **Special-purpose road classes** (`raceway`): default deny unless the user explicitly selects a profile that permits the activity and public access is proven.
5. **Local land-access roads** (`track`) and **local service roads** (`service`): retain as candidate car-access edges, but evaluate effective access purpose, surface/smoothness and endpoint/through-routing constraints.
6. **Unknown classes** (`yes` and future values): fail closed rather than inheriting the generic 25 km/h speed fallback.

This table is a source-semantics-based proposal for review, not an approved production allowlist. No code or graph filters have been changed.


#### Exact emitted `busway` edge and its adjacent road connections

The only Run #149 / Run #153 CSR edge from the 12 regional `highway=busway` ways was traced back to the package edge records:

- OSM way: `399566749`
- Directed edge: node `4022976575` → `4022976574`
- Length: 0.040280145 km (40.28 m)
- Stored speed: 25 km/h
- `oneway=true`, `bridge=no`, `tunnel=no`, `layer=0`
- Coordinates: (139.8947434, 35.3348846) → (139.8951619, 35.3350057)
- Exact OSM feature reference: https://www.openstreetmap.org/way/399566749

Both endpoints also participate in ordinary `highway=tertiary` way segments:
- Way `376768258` reaches node `4022976575` from `3803053802` and continues toward `1998202530`.
- Way `370751624` reaches node `4022976574` from `3744416023` and continues toward `3744416022`.

Thus the one generated busway edge connects two tertiary road sequences and is topologically able to act as a vehicle connector. This is a concrete candidate false inclusion, not just an unused highway class in a source count. It is rejected by the OSM `highway=busway` definition for an ordinary car regardless of whether the OSM way redundantly repeats `access=no`: the tag's documented implied access default already excludes motorists.

The exact percentage of OD paths using this 40 m edge was not measured; do not claim it is used by a current tested route. No production edge was removed.


### Local shortest-path sensitivity for the exact emitted busway edge

The Run #153 CSR was tested for the two exact endpoint nodes of the only emitted `busway` edge, way `399566749`. The test removed **only that one directed edge** from an in-memory CSR graph and reran Dijkstra between its own endpoints.

| Directed endpoint test | With busway edge | Exclude only busway edge | Delta |
|---|---:|---:|---:|
| node 4022976575 → 4022976574, distance | 0.040280145 km | 0.053359424 km | +0.013079280 km |
| same direction, edge-time estimate | 0.096672 min | 0.097907 min | +0.001235 min |
| reverse node 4022976574 → 4022976575, distance | 0.132401147 km | 0.132401147 km | 0 |

Interpretation:
- The busway edge is the shortest local connector between its two endpoints, saving about 13.08 m versus the shortest route using other road edges.
- Excluding that one edge does not disconnect its endpoints; an alternative path remains.
- There is no reverse busway edge, and reverse distance is unchanged.
- This is a local endpoint-pair graph test, not evidence that a user-facing IC/JCT or POI OD currently uses the busway edge. A broader all-OD rerun was not completed; do not extrapolate this 13 m delta to other OD pairs.
- The edge's OSM definition remains bus-only with implied `access=no`, so it is an invalid normal-car candidate even though the alternative is only 13 m longer. It is a narrowly scoped exclusion candidate with measured local connectivity impact.

No stored graph, edge, or route policy was changed by this test.
