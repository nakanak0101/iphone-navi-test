# Run #138 Highway-Class Edge Audit

## Purpose and scope

This is a read-only audit of the **already-packaged Run #138 schemaVersion 3 routing graph**. It does not change route eligibility, edge weights, the JSON schema, or the CSR experiment.

- Source package: Run #138 offline package
- Routing payload: `data/regions/chiba/chiba-routing.json.gz`
- Compressed bytes: 77,309,425
- Decompressed bytes: 937,632,805
- Routing payload SHA-256: `3864005fa647c5bbfc422cc19df4c3841938bc20ef12a1e590c66796fe4668a6`
- Graph summary: 1,944,978 nodes; 4,173,284 directed edges
- CSR sidecar: NAVICSR1 manifest reports 392,250 way slots including the reserved/sentinel slot; the JSON edge audit found 392,249 distinct `way_id` values.

The counts below are **directed edge records**, not unique physical road segments or OSM way counts. The unique-way column counts distinct `way_id` values associated with each highway class. Every edge has exactly one `highway` and `way_id` in the schemaVersion 3 payload.

## Independently reconciled highway counts

A memory-mapped scan of the decompressed payload counted every `"highway":"..."` edge field. An independent edge-object scan also grouped `from`, `to`, `highway`, and `way_id`. Both methods reconciled to the package's 4,173,284 directed-edge total. The unique-way counts sum to 392,249, matching the CSR manifest's 392,250 way slots minus its sentinel slot.

| highway | directed edges | unique OSM ways | share of edges |
|---|---:|---:|---:|
| residential | 1,294,248 | 131,321 | 31.0127% |
| unclassified | 847,358 | 67,016 | 20.3043% |
| service | 719,575 | 107,425 | 17.2424% |
| track | 637,485 | 49,751 | 15.2754% |
| tertiary | 373,343 | 20,085 | 8.9460% |
| primary | 104,233 | 4,339 | 2.4976% |
| secondary | 93,407 | 2,902 | 2.2382% |
| trunk | 67,571 | 5,171 | 1.6191% |
| motorway | 10,488 | 1,355 | 0.2513% |
| motorway_link | 10,349 | 1,309 | 0.2480% |
| trunk_link | 4,064 | 623 | 0.0974% |
| raceway | 3,056 | 39 | 0.0732% |
| tertiary_link | 1,872 | 335 | 0.0449% |
| services | 1,744 | 46 | 0.0418% |
| primary_link | 1,600 | 251 | 0.0383% |
| rest_area | 710 | 18 | 0.0170% |
| secondary_link | 482 | 52 | 0.0115% |
| corridor | 438 | 108 | 0.0105% |
| road | 350 | 24 | 0.0084% |
| platform | 296 | 17 | 0.0071% |
| living_street | 292 | 29 | 0.0070% |
| bus_stop | 166 | 15 | 0.0040% |
| elevator | 80 | 9 | 0.0019% |
| planned | 52 | 4 | 0.0012% |
| yes | 8 | 1 | 0.0002% |
| unclassified_link | 8 | 1 | 0.0002% |
| residential_link | 6 | 1 | 0.0001% |
| crossing | 2 | 1 | 0.0000% |
| busway | 1 | 1 | 0.0000% |
| **TOTAL** | **4,173,284** | **392,249** | **100.0000%** |

## High-priority anomalies in the emitted graph

The following values are not ordinary public motor-road classifications, or require more than a highway-only decision:

| highway | directed edges | unique ways | topology observed in the emitted graph |
|---|---:|---:|---|
| services | 1,744 | 46 | all 46 way graphs are closed cycles |
| rest_area | 710 | 18 | all 18 way graphs are closed cycles |
| corridor | 438 | 108 | none are closed cycles |
| platform | 296 | 17 | 15 are closed cycles |
| bus_stop | 166 | 15 | 14 are closed cycles |
| elevator | 80 | 9 | all 9 are closed cycles |
| planned | 52 | 4 | none are closed cycles |
| raceway | 3,056 | 39 | 17 are closed cycles |
| yes | 8 | 1 | one closed cycle |
| busway | 1 | 1 | one open/fragmented way |
| crossing | 2 | 1 | one open/fragmented way |

"Closed cycle" here is inferred from the directed graph by deduplicating reverse edge pairs and checking that the resulting connected way subgraph has degree 2 at every node. It is not a direct re-read of the source PBF's `area` tag. However, the exact pattern is consistent with area-perimeter geometry being emitted as a drivable ring.

Two concrete edge examples:
- `highway=services`, way `62111068`, name `道の駅；水の郷さわら`
- `highway=rest_area`, way `130932852`, name `海ほたるPA`

OpenStreetMap's tagging guidance describes `highway=services` and `highway=rest_area` as service/rest-area features mapped as areas; the access/junction roads should be represented separately, commonly with `highway=motorway_link` or `highway=service`. The current regional compiler turns a way's node sequence into edges without first distinguishing a closed feature area from a road centreline. This is a strong candidate for an area-feature guard, but exact source-PBF tag/geometry checks must precede a production patch.

Other semantics to respect:
- `highway=corridor` is a corridor inside a building.
- `highway=elevator` is a lift/elevator connector, not a road for cars.
- `highway=platform` is a passenger boarding platform.
- `highway=bus_stop` is a bus stop feature, normally mapped as a node.
- `highway=planned` redirects to the proposed-road tagging guidance; proposed features are not roads open to current traffic.
- `highway=raceway` is a motor-racing course. It is motorized in a physical sense, but is not a normal public road for general navigation.
- `highway=busway` is a dedicated bus rapid transit roadway, so it must not be assumed generally available to ordinary cars.
- `highway=road` is explicitly an unknown road type; it needs caution rather than an automatic assumption about access.

The listed anomaly candidates total 6,553 directed edges (0.1570%) and 259 unique ways. This is a diagnostic grouping, not a production deletion count. A few values may be valid in specialized cases or require access/geometry context.

## Large classes that need a more nuanced policy

- `service`: 719,575 edges / 107,425 ways (17.2424%). Do not globally exclude this class. OSRM's car profile retains `service` and applies separate penalties for `alley`, `parking`, `parking_aisle`, `driveway`, and drive-through variants. The subtype `service=*` and access tags matter.
- `track`: 637,485 edges / 49,751 ways (15.2754%). OSM describes tracks as mainly agricultural/forestry use; `tracktype=grade1..grade5` describes physical quality, not intended use. A car profile should distinguish vehicle access, surface, tracktype, and local policy rather than give every track the same default speed.
- Combined, `service` and `track` account for 1,357,060 directed edges (32.5178%). This is why a highway-only count is insufficient.

## Reference implementations and design lessons

The intent is to borrow policy structure, not copy another engine's graph or change this project's baseline:

1. **OSRM car profile**: has a restricted-highway whitelist, separates access restriction handling from road class, keeps `service` roads, applies service-subtype penalties, and has separate surface and tracktype speed tables. Its current whitelist for restricted access includes motorway through tertiary links, residential, living_street, unclassified, service, and winter-road classes; it does not include `track`. This whitelist is not a complete blanket road-class allowlist, so it must be read in context.
2. **GraphHopper**: exposes distinct `road_class`, `road_access`, `surface`, `smoothness`, and `track_type` attributes for vehicle custom models. This separation is a better design reference than treating every `highway=*` value as a single yes/no decision.
3. **OpenStreetMap tagging**: defines the semantic meaning of non-road highway features; these should not be made routable merely because the builder recognizes a non-empty highway tag.

## Current builder behavior and safe next steps

The Run #141/144 exact-source audit confirmed:
- The current exclusion list contains only `footway`, `path`, `cycleway`, `bridleway`, `steps`, `pedestrian`, `construction`, and `proposed`.
- Any other non-empty highway value can pass the highway gate when access and oneway checks pass.
- Unknown highway values receive the generic 25 km/h fallback speed.
- `destination`, `delivery`, and `customers` are accepted by the current access helper.
- The packaged edge schema retains `highway` but does not retain `service`, `tracktype`, `surface`, or per-mode access tags.

Recommended sequence, keeping schemaVersion 3 as the stable default:
1. **Do not change route filtering from these edge counts alone.** The current package lacks source tag context for every edge.
2. On the next reachable fresh PBF build, use the additive source-PBF counters to record highway ways, service subtypes, tracktypes, disposition reasons, regional survivors, and emitted directed edges. Keep the counters diagnostic-only.
3. Add independent counters for `surface`, `smoothness`, `access`, `motor_vehicle`, `motorcar`, and conditional access. Report overlaps explicitly; they must not be added as mutually exclusive totals.
4. Add a closed-area versus linear-road audit before changing the compiler. Confirm source `area`/closure and verify that area-perimeter edges disappear while legitimate service-area entry/access roads remain.
5. Test a conservative candidate allowlist or denylist against a frozen Run #138/next-fresh dataset, with Before/After node, edge, way, connectivity, and OD-route measurements. Do not ship until routing regressions and real-device memory constraints are checked.

## Verification limitations

- Run #138 is an exact historical package measurement, not a fresh December 18, 2026 OSM extract.
- Run #144 CI succeeded but could not reach Geofabrik and reused a previously verified package. Therefore it did **not** run the new source-PBF highway counters on a fresh PBF.
- The cycle analysis is derived from edge topology; the original `area` and full OSM tag sets are not present in the runtime edge records.
- No production filter, speed, route engine, schemaVersion 3 payload, default mode, or CSR activation setting was changed by this audit.

## External references

- OpenStreetMap `highway=services`: https://wiki.openstreetmap.org/wiki/Tag:highway=services
- OpenStreetMap `highway=rest_area`: https://wiki.openstreetmap.org/wiki/Tag:highway=rest_area
- OpenStreetMap `highway=corridor`: https://wiki.openstreetmap.org/wiki/Tag:highway=corridor
- OpenStreetMap `highway=platform`: https://wiki.openstreetmap.org/wiki/Tag:highway=platform
- OpenStreetMap `highway=proposed`: https://wiki.openstreetmap.org/wiki/Tag:highway=planned
- OpenStreetMap `highway` key overview: https://wiki.openstreetmap.org/wiki/Key:highway
- OSRM car profile: https://github.com/Project-OSRM/osrm-backend/blob/master/profiles/car.lua
- GraphHopper road attributes: https://docs.graphhopper.com/guides/custom-model


## Offline exclusion-scenario simulation (not a production filter)

Using the exact Run #138 NAVICSR1 binary and reconstructed `way_id -> highway` mapping from the same verified JSON payload, candidate class sets were removed **in memory only**. For every scenario, the active node set was rebuilt from the remaining directed edges; nodes with no remaining incident edges were not counted as active. Directed SCCs and weak components were recalculated after this compaction.

The OD diagnostic used the same representative coordinates and edge length/speed values as the earlier Run #138 Makuhari Station → Chiba-kita IC baseline. It is a sparse directed shortest-path / fastest-edge-time estimate without turn restrictions, road-segment snapping, vehicle legality checks, traffic, or production-router behavior.

| scenario (excluded highway values) | directed edges removed | active nodes after removal | largest SCC nodes | weak components | Makuhari → Chiba-kita shortest path | fastest-edge-time estimate |
|---|---:|---:|---:|---:|---:|---:|
| baseline (none) | 0 | 1,944,978 | 1,922,802 | 1,202 | 6.929928 km | 8.378297 min |
| area features only (`services, rest_area`) | 2,454 | 1,943,792 | 1,922,381 | 1,159 | 6.929928 km | 8.378297 min |
| indoor/transit features (`corridor, platform, bus_stop, crossing, elevator`) | 982 | 1,944,410 | 1,922,797 | 1,082 | 6.929928 km | 8.378297 min |
| all listed anomaly candidates (`services, rest_area, corridor, platform, bus_stop, crossing, elevator, planned, yes, raceway, busway`) | 6,553 | 1,941,558 | 1,921,941 | 1,024 | 6.929928 km | 8.378297 min |
| `track` only | 637,485 | 1,661,006 | 1,641,326 | 1,262 | 6.929928 km | 8.378297 min |
| area + indoor/transit sets combined | 3,436 | 1,943,224 | 1,922,376 | 1,039 | 6.929928 km | 8.378297 min |

Additional topology context:
- Baseline directed SCC count: 5,403; largest SCC 1,922,802; nodes outside largest SCC 22,176.
- Baseline weak component count: 1,202; largest weak component 1,927,822.
- Removing only `services` and `rest_area` leaves the representative OD distance and time estimate unchanged while dropping 1,186 now-isolated nodes and 2,454 directed edges.
- Removing all candidate anomaly classes listed above leaves the representative OD unchanged while dropping 3,420 now-isolated nodes and 6,553 edges.
- Removing `track` removes 637,485 directed edges (15.2754% of baseline edges) and 283,972 nodes from the active graph. The main OD does not use a track edge, so this OD fixture cannot evaluate loss of rural access. The active graph's largest SCC becomes smaller primarily because many track-connected or track-only nodes disappear; do not interpret raw SCC size as proof that tracks are globally required bridges or safe to remove.

Interpretation:
1. The Run #138 graph supports a **narrow investigation of `services` and `rest_area` area-like features first**. Their emitted ways are all closed cycles, and removing them did not affect this one OD path. This still requires source-PBF verification of `area`, geometry closure, and separately mapped access roads before any production patch.
2. The other feature candidates are small by edge count and do not change this OD fixture, but this is not enough to prove no other destinations depend on them.
3. `track` must not be globally removed based on this evidence. Its 49,751 ways and 637,485 directed edges represent a large amount of possible rural/agricultural/forestry access. Next evaluation should stratify by `tracktype`, `surface`, access tags, and geographic coverage, and should include multiple rural and emergency/essential destination OD fixtures.

These are **simulation-only Before/After measurements** against a frozen historical graph. No production filter, speed, schema, package, PWA route output, or default mode was changed. The simulation does not apply compiled turn restrictions and is not a fresh 2026-12-18 OSM data build.


## Multi-destination rural POI check: why `track` cannot be blanket-excluded

A second diagnostic compared one origin with multiple actual POI records from the same Run #138 package:
- Origin: `千葉` rail stop POI (140.1124232, 35.6134053), snapped to graph node 1,229,198 at 51.3 m.
- Destinations: 181 POI records in categories `camp_site`, `viewpoint`, and `farm`, each with nearest graph-node snap at or under 80 m. Category breakdown: 47 camp-site records, 57 viewpoint records, 77 farm records. Records can represent duplicates or POI-area representative points; they are not necessarily 181 unique physical sites or verified driveway entrances.
- Distance and fastest-edge-time Dijkstra runs were performed against the same Run #138 CSR graph. A second graph removed only `highway=track`. Parallel directed endpoint pairs were reduced to the minimum edge cost before sparse graph construction, so duplicate OSM ways were not incorrectly summed as one longer edge.
- Turn restrictions, traffic, road-segment snapping, access-tag re-evaluation and actual PWA navigation were not applied.

| measure | Run #138 baseline | all `track` edges removed |
|---|---:|---:|
| candidate POI records | 181 | 181 |
| records with a directed graph path | 174 | 160 |
| newly unreachable POI records | — | 14 |
| records whose baseline shortest path used at least one track edge | 114 / 174 | n/a |
| records whose baseline fastest-edge-time path used at least one track edge | 25 / 174 | n/a |
| still-reachable records with shortest-distance increase greater than 0.005 km (5 m) | — | 99 |
| shortest-distance increase among those 99 | — | +0.01007 to +0.95176 km |
| still-reachable records with fastest-edge-time increase greater than 0.05 min (3 s) | — | 5 |
| fastest-time increase among those 5 | — | +0.11709 to +0.36356 min |

The thresholds above exclude tiny numerical changes: at full precision, 100 still-reachable records had any positive shortest-distance increase (the smallest was +0.00216 km), and 11 had any positive fastest-edge-time increase (the smallest was +0.02009 min). The reported 99 and 5 counts use the explicit 5 m and 3 s thresholds shown in the table.

Of the 14 records that became unreachable after removing tracks, 10 had a nearest-node snap of 25 m or less. The lost records covered five camp-site POIs, five viewpoint POIs, and four farm POIs.

Examples where the track-free graph lost connectivity:
- `坂月川` viewpoint (POI id `3309473982`): 9.9 m snap; baseline route 7.030 km / 9.79 min; the baseline shortest and fastest paths each used 9 track edges; no path after track removal.
- `キャンピングヒルズ鴨川` (POI ids `4843788521` and `4844742222`): 15.1–21.9 m snaps; baseline shortest paths about 70.0 km and used 84–125 track edges; baseline fastest paths used 39–40 track edges; no path after track removal.
- `キャンプマナビス 海サイト` (POI id `9869766481`): 13.7 m snap; baseline 95.673 km / 73.50 min; shortest/fastest paths used 102/14 track edges; no path after track removal.
- `fabula glamping` (POI id `13347211131`): 24.5 m snap; baseline 49.286 km / 47.48 min; shortest/fastest paths used 90/20 track edges; no path after track removal.

Other destinations stayed reachable but had longer distance routes, including `清和県民の森キャンプ場` (baseline 57.338 km, track-free 57.860 km) and `森のまきばオートキャンプ場` (baseline 29.873 km, track-free 30.388 km).

Interpretation:
- A global `highway=track` exclusion is not supported. It removed 637,485 graph edges in the separate class-wide test and caused measurable access loss across this multi-destination POI set.
- This does **not** mean all track ways are legal or suitable for ordinary passenger cars. The result only shows that the current Run #138 graph uses them for connectivity. Vehicle suitability must be evaluated from source PBF access tags, `tracktype`, `surface`, `smoothness`, and any restrictions.
- Keep all track edges in the schemaVersion 3 default until class-specific source measurements and a multi-OD regression set support a narrower policy. Do not infer car legality from graph reachability.

This remains a frozen-data, offline graph diagnostic. The POIs are representative points, and the nearest-node snaps are not actual road-segment/driveway snaps. The values are not route guidance or real vehicle ETAs.


## Are area-feature edges actually used by routes?

The previous edge inventory found that all emitted `highway=services` and `highway=rest_area` way graphs are closed cycles. I then traced the exact CSR-selected edges on the baseline shortest-distance and fastest-edge-time paths for the 181 rural POI records.

Only these two area-feature classes appeared on those 174 baseline-reachable POI paths; the other anomaly candidates (`corridor`, `platform`, `bus_stop`, `crossing`, `elevator`, `planned`, `yes`, `raceway`, `busway`) did not appear on a selected path in this sample.

| POI destination | Feature way used | Path use |
|---|---|---|
| `守谷SAやさい村` (farm; snap 19.7 m) | `highway=services`, `守谷SA (上り)`, way `386409266` | 8 edges in shortest path and the same 8 edges in fastest path |
| `有野実苑オートキャンプ場` (camp_site; snap 50.4 m) | `highway=rest_area`, `酒々井PA (下り)`, way `444687410` | 1 edge in fastest path |
| `見晴らしのくつろぎデッキ` (viewpoint; snap 29.8 m) | `highway=rest_area`, `酒々井PA (下り)`, way `444687410` | 1 edge in fastest path |
| `佐原PA展望台` (viewpoint; snap 29.3 m) | `highway=rest_area`, `酒々井PA (下り)`, way `444687410`, and `佐原PA (上り)`, way `432545646` | 14 edges in shortest path; 4 edges in fastest path |

Examples of exact emitted edges:
- `守谷SA (上り)` way `386409266` supplies 8 consecutive path edges, each tagged `highway=services` and assigned the fallback speed 25 km/h.
- `酒々井PA (下り)` way `444687410` supplies a 12.9 m `rest_area` edge used by two fastest-time paths.
- `佐原PA (上り)` way `432545646` supplies a total of 4 edges in the fastest path to `佐原PA展望台`.

This exposes the reason a blanket edge deletion is not a complete fix: the current graph uses these closed feature polygons as connectors / endpoints because the runtime schema has no separate representation for an area feature and its routable entrance road. OSM tagging guidance describes `highway=rest_area` and `highway=services` as rest/service-area features; the junction/access road should instead be mapped separately (commonly as a `*_link` and/or an internal `highway=service` road). The way IDs above should be inspected against the source PBF and surrounding access roads before choosing the production fix.

### Simulated deletion of both classes across the 181 rural POI destinations

A frozen-Run-#138 in-memory graph was rebuilt after removing only edges whose class is exactly `services` or `rest_area`. The active node set was compacted. No PWA, schema, or stored graph was modified.

| Measure | Baseline | Remove `services` + `rest_area` |
|---|---:|---:|
| Directed edges | 4,173,284 | 4,170,830 |
| Candidate POI records | 181 | 181 |
| Reachable records | 174 | 173 |
| Newly unreachable records | — | 1 |
| Shortest distance increase > 5 m | — | 0 |
| Shortest distance increase > 0 | — | 1 (+0.00449 km) |
| Fastest time increase > 3 s | — | 3 |
| Fastest time increase range | — | +0.338 to +6.337 min |

The only newly unreachable record was `佐原PA展望台` (POI id `9365280921`, nearest-node snap 29.3 m). Fastest-time estimates became longer for:
- `見晴らしのくつろぎデッキ`: 18.951 → 25.288 min (+6.337 min).
- `有野実苑オートキャンプ場`: 34.258 → 35.678 min (+1.420 min).
- `守谷SAやさい村`: 54.282 → 54.620 min (+0.338 min); shortest distance increased only 4.49 m.

Interpretation:
1. The candidate filter has a small edge count (2,454 edges), and most rural POIs retained graph connectivity. However, it changes travel-time estimates for three destinations and removes a route to a POI located inside a PA.
2. The routes that use these class edges may not be legal or physically drivable paths; the graph-only Dijkstra calculation cannot validate them. A current route through the area ring is not automatically better than no route.
3. The robust fix is likely to preserve the feature as a POI/area while routing through explicit access roads. That may require a source-PBF area-feature guard plus better endpoint snapping to a nearby routable entrance, not merely removing all edges without reconsidering destination snapping.
4. Do not enable either a global `services`/`rest_area` filter or a replacement endpoint-snap rule until source geometry, access links, legal direction, turn restrictions, and multiple PA/SA entrance fixtures are verified.

External tagging references:
- OpenStreetMap `highway=rest_area` guidance explains that the feature can be mapped as a node or area and that the junction/access road is mapped separately: https://wiki.openstreetmap.org/wiki/Tag:highway=rest_area
- OpenStreetMap `highway=services` describes a service-area feature: https://wiki.openstreetmap.org/wiki/Tag:highway=services
- The general OSM area guidance explains closed ways and the `area:highway=*` distinction: https://wiki.openstreetmap.org/wiki/Editing_Standards_and_Conventions#Tagging_Areas

This remains a frozen Run #138 graph diagnostic: no turn restrictions, traffic, route-segment snapping, or live PBF tags were re-evaluated. Nearest-node snaps are not actual entrance snaps.


## POI representative-point to nearest-road snapping can select a facility perimeter

A direct source review of the Run #138 runtime and builder explains how the observed perimeter edges enter the route:

1. In the builder, named closed way POIs use Shapely `representative_point()` as the POI coordinate. This is an interior representative point, not an entrance coordinate.
2. In the runtime, `NaviOSMGraph.nearestSegments()` searches road segments within a caller-supplied radius (80 m in the route flow), projects the POI coordinate to candidate segments, and ranks primarily by distance (and optional heading). It has no POI-area membership or legal-entrance preference.
3. `NaviNavigation.routeFromSnaps()` then converts selected segment projections into virtual start/goal endpoints and calls the router. It does not know whether a candidate segment is a facility perimeter, an entrance road, or an internal road.

Consequently, where a closed `highway=services` / `highway=rest_area` perimeter is present in the routing graph, a POI representative point may snap to that perimeter even when a separately mapped access road is the intended vehicle entrance. The traced paths above show this is not merely theoretical in the Run #138 graph.

### Candidate data model for a later entrance-aware fix

Keep two different coordinates for a named area POI:

- `displayPoint`: existing representative coordinate for map display and search.
- `routeAccessCandidates[]`: one or more verified entrance nodes or road-segment projections, each linked to an actual routable edge / way and carrying access-purpose, direction, barrier, grade-separation and source-confidence metadata.

Candidate route access sources, in order of confidence:
1. Explicit vehicle-capable `entrance=*` node / access node that lies on or is connected to a routable road segment, with mode-specific access checked.
2. A mapped `highway=*_link` / `highway=service` road entering the facility area and connected to public roads, including internal `service=parking_aisle` roads where allowed.
3. A verified boundary intersection between the facility polygon and a routable entrance/access road, with turn restrictions and grade separated crossings preserved.
4. No safe candidate: keep the POI searchable/displayable but report "route access not verified"; do not silently snap to the facility boundary ring.

Do not simply select the nearest road inside a polygon. Internal roads may be separated by barriers, have customer-only/destination-only access, or represent pedestrian/maintenance ways. A candidate should be connected to an actual external car-access path and pass mode/access/oneway/barrier checks.

### Endpoint routing behavior to test

- POI display pin remains at the existing representative point.
- Route destination uses verified entrance/access candidates, not the POI centroid/perimeter.
- If multiple entrances are verified, choose among them using complete route cost, not distance-to-POI alone.
- Entrance candidate must preserve directed edge orientation, the correct incoming/outgoing `way_id`, layer/bridge/tunnel metadata, and turn restriction state.
- A POI without a verified vehicle entrance remains visible in search but should not create a false route to a perimeter edge.
- A user selecting a road-segment destination rather than a POI can continue to use the existing nearest-segment snap path.

This is an architecture proposal. The current schemaVersion 3 POI format, route snapping, and graph behavior remain unchanged.


### The current way-POI index does not explicitly classify `highway=services` / `highway=rest_area`

The exact Run #149 builder source also confirms that named **way** POIs currently select their category from:

`amenity`, `shop`, `tourism`, `leisure`, `railway`, `public_transport`, or `building`.

The way-level POI category expression does not include `highway`. Node POIs use a different expression that does include `highway`, so this distinction applies specifically to named way POIs.

Implication:
- A closed way tagged only `highway=services` or `highway=rest_area` is compiled into the routing graph (unless rejected by another existing rule), but is not automatically added to the way-POI search index merely because of that highway value.
- A named shop, farm, viewpoint, parking facility, or other POI inside the same service/rest area may still be independently indexed from its own tags. Its representative point can then snap to a nearby perimeter edge, as shown in the path-use audit.
- The facility area, its searchable/displayable POI identity, and its car-access entrance are therefore three separate concepts that the current graph/POI schema does not explicitly connect.

A future additive POI design should explicitly recognize service/rest-area feature ways for search/display, while keeping their perimeter geometry out of the routable road candidate set unless it is independently verified as a vehicle road. The POI should link to one or more verified entrance/access candidates, not simply to the nearest point on the polygon boundary.

This is a source-code characterization of the current candidate builder, not a statement that the production PWA already has this proposed POI/entrance model.
