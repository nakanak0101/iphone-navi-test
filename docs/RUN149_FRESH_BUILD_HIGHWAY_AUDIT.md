# Run #149 Fresh Chiba Build: Highway, Access and Geometry Audit

## Build provenance and verification

- GitHub Actions workflow: Run #149, ID `50287655017`
- Run conclusion: success; all 44 workflow steps succeeded.
- Source extract: `kanto-261217.osm.pbf`
- Source date: 2026-12-17
- Dated source URL: https://download.geofabrik.de/asia/japan/kanto/kanto-261217.osm.pbf
- `freshSourceBuild=true`; workflow steps that download/reuse the previously verified package were skipped. The build consumed the downloaded dated PBF, not Run #139/144's reused fixture.
- The PBF itself was not retained as an Artifact. The builder-computed source PBF SHA-256 is recorded in the packaged routing payload's `metadata.pbfSha256`: `4f6346ebe461278292d004696cce8902dbd5be676ef7b525d08b897e4097cc25`. The separate `build-report.json` does not duplicate that hash; it records the dated PBF filename/URL and `freshSourceBuild=true`. Because the original PBF is not retained, the hash is a builder-reported checksum rather than an independently recomputed checksum.
- The routing payload's legacy `metadata.sourcePbf` / `metadata.sourceUrl` still show the pre-rewrite `kanto-latest.osm.pbf` alias. The build wrapper log and `build-report.json.dataSnapshot` record the actual dated target `kanto-261217.osm.pbf` and dated URL. For source-date provenance, use the dated `dataSnapshot` plus the successful fresh-source workflow log; for content identity, use the builder-computed `metadata.pbfSha256` above. The alias mismatch is metadata provenance only and does not affect routing graph contents.

Run #149 artifacts:
- Offline package: 188,212,170 bytes; SHA-256 `c15927daa5d03f83701eedfe8cdbe36f6fc47945bfa9f9178223b40b0b63bde3`.
- Build diagnostics: 11,030 bytes; SHA-256 `7ba505f33d6dbad9b27504f4198c6c371ff16bb948205a8d57a96ed82149469a`.
- Standalone experimental CSR artifact: 39,795,131 bytes; SHA-256 `33ac6dde95c20d2723b2587b929171ebd7700055ab47167445e63d0b1e3122da`.
- Routing payload `chiba-routing.json.gz`: 77,318,382 bytes; SHA-256 `820600b40ba5936f547468f4b7937dad115f26fda663af36728a486638c6c02d`.
- Routing JSON uncompressed size measured by the package audit: 937,666,415 bytes (about 937.7 MB); POI JSON uncompressed size 29,449,657 bytes; address JSON uncompressed size 2,867,028 bytes. This is a file-size/decompression measurement, not JavaScript heap or iPhone/WebKit RAM.
- PMTiles: 99,001,018 bytes; SHA-256 `3c37a7e8085256e31480f91c431722d3a6e812e27cb89a85f95b0adaa09c8c74`; 24 verified 4 MiB chunks.
- Offline PMTiles streaming regression used the actual archive and catalog: 9,993 tile entries, zoom 0–15, catalog checksum verified. Workflow step 34 passed.
- Standalone CSR: NAVICSR1 v1.0, schemaVersion 3 source, 1,945,027 nodes, 4,173,293 directed edges, 392,282 way slots, 610 turn relations seen, 598 rows compiled, 12 rows skipped (4 missing from-way and 8 missing to-way). File 98,468,918 bytes; SHA-256 `c3252e5d7f9f3e221b1d4ca1837c388ecb59bf881cdafbd3bf25f357cec88805`. It loaded and passed structural validation plus a sample Dijkstra route, but remains separate and is not consumed by the PWA.

## Graph delta against Run #138

| Measure | Run #138 (2026-12-15) | Run #149 (2026-12-17) | Delta |
|---|---:|---:|---:|
| Nodes | 1,944,978 | 1,945,027 | +49 |
| Directed edges | 4,173,284 | 4,173,293 | +9 |
| POIs | 90,723 | 90,734 | +11 |
| PMTiles bytes | 98,985,992 | 99,001,018 | +15,026 |
| Routing gzip bytes | 77,309,425 | 77,318,382 | +8,957 |
| Compiled turn-restriction candidates | 609 | 610 | +1 |
| Unsupported access ways skipped | 21,331 | 21,338 | +7 |

The edge total remains exceptionally stable across the two fresh dated extracts: +9 directed edges out of 4,173,284 (about +0.0002%). This does not mean that all tags are unchanged; it means the current builder's final graph structure is close for this region.

## PBF-wide highway source counts

The new no-filter accounting observed 2,457,003 PBF-wide OSM ways with a non-empty `highway` tag across 44 values, plus 8,414,024 way callbacks without a highway tag. These are **Kanto PBF-wide source counts**, not Chiba-only counts.

Top PBF-wide highway-tagged way counts:

| highway | source ways |
|---|---:|
| residential | 568,167 |
| service | 540,002 |
| footway | 423,344 |
| unclassified | 369,794 |
| track | 183,117 |
| path | 99,329 |
| tertiary | 94,764 |
| steps | 53,895 |
| primary | 27,689 |
| trunk | 23,218 |
| secondary | 21,485 |
| pedestrian | 15,241 |
| cycleway | 12,267 |
| motorway | 6,972 |
| motorway_link | 6,594 |

The complete per-class counts and mutually exclusive dispositions are in the package's `build-report.json`. For every one of the 44 highway classes the accounting equation reconciles:

`sourcePbfWaysSeen = excludedByHighwayExclusion + rejectedByAccess + rejectedByOneway + rejectedByInsufficientGeometry + outsideRegionalBBox + retainedInRegionalBBox`.

This proves the source way accounting is complete for the reported highway classes; it is not an assessment of whether each accepted class is legally drivable.

## Chiba regional retention and edge classes

| Regional report field | Total |
|---|---:|
| `outsideRegionalBBox` | 1,208,663 ways |
| `retainedInRegionalBBox` | 620,515 ways |
| `retainedInRegionalBBoxZeroEdgeWays` | 228,234 ways |
| `compiledDirectedEdges` | 4,173,293 directed edges |

Non-zero directed edge counts by highway class match the Run #138 distribution closely:

| highway | Run #138 edges | Run #149 edges | delta |
|---|---:|---:|---:|
| residential | 1,294,248 | 1,294,208 | -40 |
| unclassified | 847,358 | 847,429 | +71 |
| service | 719,575 | 719,637 | +62 |
| track | 637,485 | 637,501 | +16 |
| tertiary | 373,343 | 373,238 | -105 |
| primary | 104,233 | 104,236 | +3 |
| secondary | 93,407 | 93,407 | 0 |
| trunk | 67,571 | 67,573 | +2 |
| motorway | 10,488 | 10,488 | 0 |
| motorway_link | 10,349 | 10,349 | 0 |
| raceway | 3,056 | 3,056 | 0 |
| services | 1,744 | 1,744 | 0 |
| rest_area | 710 | 710 | 0 |

All other non-zero edge classes also match the Run #138 counts. The entire 29-class output sums to exactly 4,173,293 edges.

In particular, `service` and `track` account for 1,357,138 directed edges together (32.52% of the graph). They must not be removed globally. Run #138's rural POI simulation already showed that a blanket track exclusion removes 14 reachable candidate destinations, so retain the class pending much more specific tag/access evaluation.

## Service and track source details

### `highway=service`

PBF-wide source ways:
- no `service` subtype: 179,739
- `alley`: 259,009
- `parking_aisle`: 59,705
- `driveway`: 41,043
- `drive-through`: 351
- `emergency_access`: 71
- additional rare/malformed values are preserved in the raw report.

Chiba retained `service` ways: 177,101; emitted 719,637 directed edges; 69,667 retained ways emitted zero edges.

### `highway=track`

PBF-wide source ways:
- no `tracktype`: 136,379
- grade1: 42,327
- grade2: 1,974
- grade3: 1,269
- grade4: 679
- grade5: 488
- grade6: 1

Chiba retained `track` ways: 67,192; emitted 637,501 directed edges; 17,438 retained ways emitted zero edges.

These are source-PBF-wide subtype counts. The first-generation report does not yet cross-tabulate tracktype/surface/access by highway and region; that is the next no-filter diagnostic extension.

## Area-feature geometry findings

PBF-wide geometry diagnostics report:

| highway | source ways | closed ways | `area=yes` | area tag missing |
|---|---:|---:|---:|---:|
| services | 228 | 228 | 123 | 104 |
| rest_area | 97 | 97 | 57 | 40 |
| service | 540,002 | 3,063 | 196 | 539,806 |
| track | 183,117 | 86 | 0 | 183,117 |
| residential | 568,167 | 753 | 1 | 568,166 |
| motorway | 6,972 | 0 | 0 | 6,972 |

The `services` and `rest_area` closed-way totals are source-PBF-wide, not necessarily all inside Chiba. Within the Chiba build bbox:
- `services`: 57 ways retained, 46 ways emitted edges (1,744 edges), 11 retained ways emitted zero edges.
- `rest_area`: 39 ways retained, 18 ways emitted edges (710 edges), 21 retained ways emitted zero edges.

Therefore the previous Run #138 finding that these classes appear as closed loops is reproduced by a fresh, newer PBF. However, **do not delete all their edges automatically**: the Run #138 POI audit traced a small number of PA/SA POI paths onto these perimeter edges. A safe fix needs to preserve the facility POI/display identity and connect route endpoints to verified vehicle entrances and internal car-access roads, rather than snap a POI representative point to the nearest perimeter ring.

## PBF-wide tag-value dimensions and important scope boundary

The first-generation report also counts PBF-wide values for `surface`, `smoothness`, `access`, `vehicle`, `motor_vehicle`, `motorcar`, `oneway`, conditional variants, `service`, `tracktype`, `area` and `indoor`.

Examples:
- `access`: private 15,741; yes 7,837; no 7,808; customers 1,552; permissive 1,039; destination 654; permit 630.
- `motor_vehicle`: no 3,952; yes 819; private 499; permissive 438; destination 366; permit 191; designated 186; customers 93.
- `motorcar`: designated 10,576; no 755; yes 204; destination 68; permissive 54; private 19; delivery 15; customers 8.
- `surface`: asphalt 155,866; paved 152,454; paving_stones 17,808; concrete 6,483; gravel 4,926; unpaved 4,275; ground 2,971; dirt 2,004; compacted 1,340; fine_gravel 1,110.
- `smoothness`: excellent 12,871; good 2,078; intermediate 643; bad 229; impassable 80.

Important: the Run #149 report's initial `sourcePbfTagDimensions` are **PBF-wide aggregate counts by tag key/value, not cross-tabulated by highway**. Likewise, `sourcePbfGeometryDimensions` are PBF-wide, not a Chiba-only geometry table. Do not combine the separate totals to infer regional combinations such as "Chiba track ways with gravel surface and motorcar=destination".

A separate PR #16 diagnostic extension produces:
- `sourcePbfTagDimensionsByHighway[highway][tag][value]`
- `regionalTagDimensionsByHighway[highway][tag][value]`
- `regionalGeometryDimensionsByHighway[highway]`

The extension passed its synthetic reconciliation tests in Run #153, and the resulting regional counts were collected from a fresh build of the same dated 2026-12-17 PBF snapshot. See `docs/RUN153_REGIONAL_TAG_CROSSTAB_AUDIT.md` for the measured Chiba values and the important limitation that the first-stage tables are marginals, not joint tag intersections.

## Turn restriction accounting

PBF-wide source restriction relations: 6,941 (Run #138: 6,940).
- 610 compiled candidates (Run #138: 609)
- 4,524 compiled candidates outside the regional graph
- 1,018 unsupported semantics
- 770 malformed
- 19 filtered by profile (`except=motorcar`)
- 300 conditional restrictions among the PBF-wide relation dimensions
- 536 via-way restrictions among relation dimensions

The package's warning remains: via-way and conditional restrictions are not compiled; same-way non-U-turn restrictions remain unsupported; vehicle dimensions/weights are not modeled. CSR has 598 rows after it cannot map 4 from-way and 8 to-way indexes. JSON schemaVersion 3 remains the authoritative router data.

## Decisions

1. Keep the current schemaVersion 3 JSON.gz package as the PWA default.
2. Keep NAVICSR1 in a separate experimental artifact and default-OFF.
3. Do not apply global `track`, `service`, `services`, or `rest_area` filters from these counts alone.
4. The next safe work item is the measurement-only source and regional cross-tab. After it passes, inspect Chiba's exact class/tag combinations and build multiple OD regressions before proposing any narrow eligibility change.
5. A longer-term POI/entrance-aware model should separate facility display points from verified road entrances and internal car-access roads.
6. No iPhone Safari/physical-device testing is claimed.

## Source and artifact checks

- The workflow recorded the dated PBF filename and URL in `dataSnapshot`; the routing payload metadata additionally records builder-computed `pbfSha256` above. The PBF bytes themselves are not retained in the package, so the recorded PBF hash could not be independently recomputed after the job. Graph gzip, PMTiles, CSR, package and diagnostic artifact checksums were independently verified.
- The package artifact SHA-256 above was independently recomputed from the downloaded ZIP and matched the GitHub Actions artifact digest.
- The CSR artifact digest was independently recomputed and matched.
- The offline PMTiles full archive checksum and all 24 4 MiB chunk checks were verified in CI.



## Run #149 fresh-graph rural POI sensitivity

The Run #149 CSR was independently loaded and mapped back to the exact `highway` class and OSM `way_id` for each edge by scanning the same package's schemaVersion 3 routing JSON. The mapping reconciled to 4,173,293 edges and 392,281 distinct way IDs. We then repeated the 181-record rural POI test on this new graph.

- Origin: the package's `千葉` stop POI (140.1124232, 35.6134053), nearest-node snap 51.32 m.
- Destination set: 181 records with nearest-node snap at or below 80 m: 77 farm, 57 viewpoint, and 47 camp-site records.
- Route calculations: directed Dijkstra over the edge distance and edge-length/speed costs. Parallel directed pairs are collapsed by minimum cost before sparse graph construction.
- Not applied: turn restrictions, traffic, route-segment snapping, entrance verification, access-purpose qualification, or the production PWA router.

### Track removal

| Measure | Baseline | Remove all `track` edges |
|---|---:|---:|
| Directed edges | 4,173,293 | 3,535,792 |
| Active graph nodes | 1,945,027 | 1,661,049 |
| Reachable POI records | 174 | 160 |
| Newly unreachable records | — | 14 |
| Still-reachable routes with any positive shortest-distance increase | — | 100 |
| Shortest-distance increase range | — | +0.002156 to +0.951759 km |
| Still-reachable routes with any positive fastest-time increase | — | 11 |
| Fastest-time increase range | — | +0.02009 to +0.36356 min |

Ten of the 14 records that became unreachable were snapped within 25 m:
- `坂月川` viewpoint, ID `3309473982`, snap 9.9 m.
- `お百姓市場 房総の蔵` farm, ID `4533081650`, snap 19.9 m.
- `キャンピングヒルズ鴨川`, IDs `4843788521` and `4844742222`, snaps 21.9 m and 15.1 m.
- `柿木第二トンネル` and `永昌寺トンネル`, snaps 0.0 m and 3.0 m.
- `キャンプマナビス 海サイト`, ID `9869766481`, snap 13.7 m.
- `第二五之町踏切`, ID `12966853290`, snap 21.8 m.
- `fabula glamping`, ID `13347211131`, snap 24.5 m.
- `館山パイオニアファーム`, OSM way `1146099833`, snap 16.2 m.

This fresh-data result independently reproduces the earlier Run #138 conclusion: `track` is too connected and too important to rural destination reachability to remove globally. It does not mean every track is suitable for an ordinary passenger car; access, tracktype and surface still need a narrower policy.

### `services` and `rest_area` removal

| Measure | Baseline | Remove both classes |
|---|---:|---:|
| Directed edges | 4,173,293 | 4,170,839 |
| Active graph nodes | 1,945,027 | 1,943,841 |
| Reachable POI records | 174 | 173 |
| Newly unreachable records | — | 1 |
| Routes with any positive shortest-distance increase | — | 1 (+0.004488 km) |
| Routes with any positive fastest-time increase | — | 3 |
| Fastest-time increase range | — | +0.338 to +6.337 min |

The newly unreachable record was `佐原PA展望台` (ID `9365280921`, snap 29.3 m). Fastest-time estimates increased for:
- `見晴らしのくつろぎデッキ`: 18.951 → 25.288 min (+6.337 min).
- `有野実苑オートキャンプ場`: 34.258 → 35.678 min (+1.420 min).
- `守谷SAやさい村`: 54.282 → 54.620 min (+0.338 min); shortest distance changed by only 4.49 m.

### Exact perimeter ways on baseline POI paths

The new graph's baseline shortest/fastest paths use the same named perimeter features:

| POI | Feature way | Observed selected path edges |
|---|---|---|
| `守谷SAやさい村` (ID `4973487698`) | `services` `386409266`, `守谷SA (上り)` | 8 in shortest path and 8 in fastest path |
| `有野実苑オートキャンプ場` (ID `6634762985`) | `rest_area` `444687410`, `酒々井PA (下り)` | 1 in fastest path |
| `見晴らしのくつろぎデッキ` (ID `9365051412`) | `rest_area` `444687410`, `酒々井PA (下り)` | 1 in fastest path |
| `佐原PA展望台` (ID `9365280921`) | `rest_area` `444687410` (`酒々井PA (下り)`) and `432545646` (`佐原PA (上り)`) | 14 in shortest path and 4 in fastest path |

The three inspected OSM feature ways contain 56, 102, and 76 directed edges respectively; every edge uses the current unknown-class fallback speed of 25 km/h. This is direct evidence that the perimeter feature edges participate in the fresh graph's paths, not only in the old Run #138 graph.

### Interpretation and limits

- Removing all `services`/`rest_area` edges has a smaller impact than removing all `track` edges, but it removes a legitimate route to a PA destination and lengthens fastest-time estimates for other PA/SA-related POIs.
- The current nearest-node/segment logic can snap a POI representative point to the closest perimeter edge rather than an actual entrance. Deleting perimeter edges without introducing entrance-aware candidate routing can make the POI unreachable.
- The preferred future model is still: preserve the area as searchable/displayable POI geometry, keep the perimeter out of the car graph unless independently road-verified, and route to verified vehicle entrances or internal service roads.
- These are frozen Run #149 graph simulations, not real-world drive tests or production PWA route output. Nearest graph-node snaps are not entrance snaps; turn restrictions and access-purpose rules were not applied.


## 8. Regional tag cross-tab diagnostic extension (Run #153)

A follow-on measurement-only extension was added to PR #16 after the Run #149 fresh-build audit:

- Source PBF cross-tabs: `sourcePbfTagDimensionsByHighway[highway][tag][value]`.
- Chiba-retained cross-tabs: `regionalTagDimensionsByHighway[highway][tag][value]`.
- Chiba-retained geometry cross-tabs: `regionalGeometryDimensionsByHighway[highway]`.

For every highway class, each tracked source tag dimension must sum exactly to the source-PBF highway-way count. For each Chiba-retained highway class, every tag dimension and each of the three geometry dimensions (`closedWay`, `areaTag`, and `closedWayByAreaTag`) must sum exactly to the retained-way count. The `(missing)` bucket is explicit, so absence is not silently omitted from the reconciliation.

### Run #153 CI/source verification so far

- Run #153 ID: `50295381526`, PR #16 head `e41ce67c1e738cbcbf5ea872f6f81fcf7ee5a601`.
- Step 25, "Add highway x tag-value source and Chiba regional cross-tabs": success.
- Routing contract tests, CSR builder/loader tests, and Python/shell static checks: success.
- Exact source audit artifact ID `17225289989`, SHA-256 `39b76aaf6e69dbdfa78a5413a4b19ef76d0cd102bcc6cb899eea5146d0a3d529`.
- All nine files in that artifact's `SHA256SUMS.txt` passed independent `sha256sum -c`.
- The three diagnostic patch tests (road class, closed-way geometry, regional tag cross-tabs) were rerun independently from the archived source and all passed; the six routing-rule unit tests and Python compilation also passed.

At the time of this note, Run #153 was still in the Chiba PBF build step (step 31). Therefore **no Run #153 cross-tab data values are claimed yet**. The Run #149 numbers above remain the latest completed fresh-build measurements. The cross-tab patch changes measurement/report fields only; it does not change road eligibility, speed, the routing edge schema, or the production router.


### Adjacent-way topology and directed entrance links at the three PA/SA perimeter features

A full direction-preserving scan enumerated every emitted edge on other graph ways that touches a node belonging to the three perimeter feature ways. This scan keeps **all directed segments** instead of collapsing each adjacent OSM way to a single representative edge.

| Perimeter feature | Feature nodes | Feature directed edges | Nodes with another way incident | Adjacent ways |
|---|---:|---:|---:|---|
| `services` `386409266` (守谷SA 上り) | 28 | 56 | 2 | two short bidirectional `service` ways: `1593955853`, `1593955844` |
| `rest_area` `444687410` (酒々井PA 下り) | 51 | 102 | 3 | one-way `motorway_link` ways `444687408`, `43765344`; two bidirectional `residential` ways `999882362`, `999882363` |
| `rest_area` `432545646` (佐原PA 上り) | 38 | 76 | 2 | one-way `motorway_link` ways `454396645`, `43991001` |

At each of the four PA perimeter nodes where a one-way motorway-link way joins the `rest_area` feature, the emitted one-way link contains **both an incoming segment to the shared perimeter node and an outgoing segment from that node**. The link is a continuous one-way path passing through the junction node; the graph therefore has a directed connection from the link into the perimeter graph, as well as from the perimeter junction out along the link.

| PA | OSM link way | Incoming edge to perimeter node | Outgoing edge from perimeter node |
|---|---|---|---|
| 酒々井PA | `43765344` | `1830189139 → 1830189142` | `1830189142 → 13967839565` |
| 酒々井PA | `444687408` | `8315007947 → 8315007657` | `8315007657 → 13967839574` |
| 佐原PA | `454396645` | `1829886920 → 8321596297` | `8321596297 → 6449142461` |
| 佐原PA | `43991001` | `559377630 → 8321596298` | `8321596298 → 5511412564` |

For 守谷SA, the adjacent `service` ways are bidirectional at their shared feature nodes:
- way `1593955844`: `14486072356 → 14486072357` and `14486072357 → 14486072356`; it also joins node `14486072357` to `14486072359` in both directions.
- way `1593955853`: `14486072401 → 14486072402` and `14486072402 → 14486072401).

At 酒々井PA, two additional `residential` ways meet the perimeter at node `8315007960`:
- way `999882362` is bidirectional and tagged as a bridge on layer 1.
- way `999882363` is bidirectional on layer 0.

#### Correction to the earlier adjacency summary

An earlier quick summary grouped incident edges by OSM way ID and retained only one representative directed edge per way. That accidentally kept the outgoing half of each one-way motorway-link at the perimeter node and omitted its incoming half. The full segment-by-segment scan above corrects that: **the one-way links do have an incoming direction at the shared perimeter node.** There is no basis for saying that the PA entrance is absent at these particular nodes.

#### What still needs checking

The corrected topology does not make the `rest_area` perimeter a verified drivable road. It only confirms that directed motorway-link edges connect to the perimeter graph at those nodes. The remaining concern is that the builder emits all segments of the closed `rest_area` perimeter as 25 km/h road edges, and the route graph can then use the perimeter as an internal connector between access links and POI snaps. The source geometry/tag means this feature may represent the facility area rather than its vehicle road centreline.

A targeted production snap-function reproduction was then run on a local subgraph extracted from the same Run #149 package. The subgraph included 17,106 nearby nodes and 35,411 directed edge records within a 0.02-degree window around the four POIs. The exact bundled `NaviOSMGraph.nearestSegments()` implementation was loaded in Node.js, with the normal route-flow arguments (`maxMeters=80`, no heading, `limit=8`), and its candidate list was passed through the same compatibility predicate used by `routeFromSnaps()` (distance +8 m, score +12, and projected snap points within 8 m).

| POI | Nearest segment | Distance | Compatible candidates returned |
|---|---|---:|---|
| `守谷SAやさい村` | `service` way `1593955846` | 19.03 m | 8; all are internal `service` ways `1593955846` / `1593955845` |
| `有野実苑オートキャンプ場` | `residential` way `122640706` | 50.27 m | 2; both directions of the same residential segment |
| `見晴らしのくつろぎデッキ` | `residential` way `590329463` | 13.96 m | 2; both directions of the same residential segment |
| `佐原PA展望台` | `rest_area` perimeter way `432545646` | 20.78 m | 3; two directions of the perimeter segment and one `motorway_link` candidate |

For `佐原PA展望台`, a directed `motorway_link` segment on way `454396645` is 25.31 m from the POI. Its projected snap is 4.54 m from the closest perimeter projection, so it also survives the current compatibility predicate. The current route flow can therefore evaluate both a perimeter candidate and a plausible one-way ramp candidate for that POI. This is encouraging: the actual one-way entrance link is not excluded by the 8 m compatibility stage in this fixture.

For `守谷SAやさい村`, the `services` perimeter way `386409266` is 31.92 m away, while the closest internal `service` segments are 19.03–19.70 m away. The perimeter edges are used by the Dijkstra path as intermediate connectors, not as the closest goal-snap candidates in this reproduction.

Important limits:
- This executes the exact `nearestSegments()` function and exact snap-compatibility predicate from the bundled production source on a local edge/node subgraph. It does **not** load the entire 937 MB routing JSON into the runtime object graph, and it does not call `NaviNavigation.routeFromSnaps()` / `NaviRouter.findPath()` on the full graph.
- The 181-record Dijkstra scenarios earlier in this audit use nearest graph nodes; they are **not production endpoint-snap or PWA route results**.
- The snap reproduction shows that the one-way ramp can be a compatible candidate, but does not prove which candidate the full route search chooses once all route costs, turn restrictions, and graph connections are considered.

Consequently:
- The corrected topology does not support saying PA/SA entrances are missing. Keep the mapped one-way ramp directions unchanged; do not synthesize reverse edges.
- The remaining issue is whether the `rest_area` / `services` perimeter edges should act as drivable internal connectors and whether the POI's route candidates should prioritize verified entrance/internal car-access roads over the feature boundary.
- Do not delete the perimeter edges or links until a full production-router regression confirms the correct PA/SA entrance path and destination approach.

This was derived from the emitted Run #149 graph edge records. It does not substitute for checking the full source PBF relations, physical signage, aerial imagery, or actual ramp geometry, and it does not claim that all PA/SA access paths are complete.


## 9. Fresh Run #149 directed connectivity audit

The Run #149 NAVICSR1 CSR was independently loaded into a SciPy sparse directed adjacency matrix. Strongly connected components (SCCs), weak components, indegree and outdegree were recomputed from the raw CSR offsets/targets. Every directed edge is included; no highway class, restriction, or node was filtered.

| Measure | Run #138 | Run #149 | Delta |
|---|---:|---:|---:|
| Nodes | 1,944,978 | 1,945,027 | +49 |
| Directed edges | 4,173,284 | 4,173,293 | +9 |
| Directed SCC count | 5,403 | 5,399 | -4 |
| Largest directed SCC | 1,922,802 | 1,922,873 | +71 |
| Nodes outside largest directed SCC | 22,176 | 22,154 | -22 |
| Largest SCC share | 98.8598% | 98.8610% | +0.0012 pp |
| Weak component count | 1,202 | 1,198 | -4 |
| Largest weak component | 1,927,822 | 1,927,893 | +71 |
| Nodes outside largest weak component | 17,156 | 17,134 | -22 |
| Outdegree-zero nodes | 252 | 252 | 0 |
| Indegree-zero nodes | 277 | 277 | 0 |
| Nodes with both in/out degree zero | 0 | 0 | 0 |

Degree distribution also remained unchanged:
- Maximum outdegree / indegree: 11 / 10.
- Median outdegree / indegree: 2 / 2.
- P95 outdegree / indegree: 3 / 3.
- Directed singleton SCCs: 4,127 in both builds.

Interpretation:
- The largest directed SCC contains about 98.86% of all graph nodes in both snapshots. The biggest component gains only 71 nodes even though the source PBF changed by two days.
- The component counts each decrease by four; this is a small topology change relative to 1.945 million nodes.
- Stable global connectivity does not prove every origin/destination path is unchanged, nor does it establish legal vehicle access. The POI-specific diagnostics above show that small feature/edge differences can still affect some endpoints and route costs.
- Do not prune the 22,154 nodes outside the largest SCC merely because they are outside the giant SCC; many may be valid one-way stubs, cul-de-sacs, private/local destinations, or directed subnetworks. Any pruning would require destination coverage and OD evidence.

Method: SCC and weak-component labels were computed directly from the Run #149 CSR `node_edge_offsets` and `edge_target` arrays. This is a graph-connectivity measurement only; compiled turn restrictions are not applied in the component calculation. It is not an actual PWA route or a vehicle-access legality audit.


## Directed connectivity comparison against Run #138

A sparse graph analysis was run on the exact Run #149 NAVICSR1 binary using its CSR offsets and target arrays. The same SciPy directed strong/weak component calculation was previously run on Run #138.

| Metric | Run #138 | Run #149 | Delta |
|---|---:|---:|---:|
| Nodes | 1,944,978 | 1,945,027 | +49 |
| Directed SCC count | 5,403 | 5,399 | -4 |
| Largest SCC | 1,922,802 | 1,922,873 | +71 |
| Largest SCC share | 98.8598329% | 98.8609927% | +0.0011598 pp |
| Nodes outside largest SCC | 22,176 | 22,154 | -22 |
| Singleton SCCs | 4,127 | 4,127 | 0 |
| Weak component count | 1,202 | 1,198 | -4 |
| Largest weak component | 1,927,822 | 1,927,893 | +71 |
| Largest weak-component share | 99.1179335% | 99.1190868% | +0.0011533 pp |
| Nodes outside largest weak component | 17,156 | 17,134 | -22 |
| Outdegree-zero nodes | 252 | 252 | 0 |
| Indegree-zero nodes | 277 | 277 | 0 |
| Nodes with both indegree/outdegree zero | 0 | 0 | 0 |
| Maximum outdegree / indegree | 11 / 10 | 11 / 10 | unchanged |
| Median outdegree / indegree | 2 / 2 | 2 / 2 | unchanged |
| P95 outdegree / indegree | 3 / 3 | 3 / 3 | unchanged |

Run #149 CSR binary:
- Bytes: 98,468,918
- SHA-256: `c3252e5d7f9f3e221b1d4ca1837c388ecb59bf881cdafbd3bf25f357cec88805`

Run #138 CSR binary:
- SHA-256: `748476d0c721af27c42b7c62825df6b3f40a8a95fce0e53518a31fc594bc0a82`

Interpretation:
- The latest dated source extract adds 49 graph nodes and 9 directed edges, but the large-scale topology remains almost unchanged.
- The largest directed SCC grows by 71 while its share changes by only about 0.00116 percentage points.
- This is topology stability, not a legality test. SCC membership does not establish that a road is open to ordinary cars, and it is not a basis for deleting smaller components.
- The CSR remains a separate experimental artifact. The production PWA continues to use schemaVersion 3 JSON.gz, and no iPhone/Safari performance or real-device behavior is inferred from this sparse graph analysis.


## Directed-connectivity sensitivity to highway-class deletion (Run #149 CSR)

Using the exact Run #149 CSR binary, the way-index → highway mapping was reconstructed from the same Run #149 schemaVersion 3 routing JSON. Each candidate scenario removed only matching directed edges in memory. The active node set was rebuilt from remaining edge endpoints before recomputing directed SCCs and weak components. No production graph or package was modified.

| Scenario | Edges remaining | Edges removed | Active nodes | Nodes removed from active graph | SCC count | Largest SCC | Nodes outside largest SCC | Weak components | Largest weak component |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline | 4,173,293 | 0 | 1,945,027 | 0 | 5,399 | 1,922,873 | 22,154 | 1,198 | 1,927,893 |
| Remove `services` + `rest_area` | 4,170,839 | 2,454 | 1,943,841 | 1,186 | 5,356 | 1,922,452 | 21,389 | 1,155 | 1,927,472 |
| Remove `track` | 3,535,792 | 637,501 | 1,661,049 | 283,978 | 5,484 | 1,641,403 | 19,646 | 1,257 | 1,646,475 |
| Remove all listed anomaly candidates (`services, rest_area, corridor, platform, bus_stop, crossing, elevator, planned, yes, raceway, busway`) | 4,166,740 | 6,553 | 1,941,607 | 3,420 | 5,209 | 1,922,012 | 19,595 | 1,020 | 1,927,032 |

Interpretation and limits:
- `track` deletion removes 283,978 nodes from the active graph and reduces the largest SCC from 1,922,873 to 1,641,403. The number of nodes outside the largest SCC is not a direct unreachable-destination count: SCCs measure mutual reachability, whereas OD path tests determine reachability from a given origin.
- Removing `services/rest_area` leaves 1,943,841 active nodes and 4,170,839 directed edges; the largest SCC changes by -421 nodes. This demonstrates a small but non-zero topology effect, consistent with area-feature edges participating in access to some POIs.
- The anomaly-candidate set changes the component counts and prunes 3,420 edge-isolated nodes. It is not proof all these classes are non-drivable in every circumstance.
- Read these component results together with the 181-POI OD simulation above. The OD test directly observed 14 lost destinations under track deletion and one under services/rest_area deletion.
- None of these scenarios applies turn restrictions, source access re-evaluation, traffic or real route-segment snapping. They are graph-only sensitivity tests, not a legal-road assessment or production-router output.
- Do not use SCC size as an automatic pruning rule.


## Makuhari Station ↔ Chiba-kita IC OD regression against Run #138

The same representative coordinates used in the Run #138 OD graph diagnostic were re-snapped to the Run #149 CSR:
- Makuhari Station: (35.65938, 140.05795) → nearest Run #149 node 1,932,563; snap distance 47.88 m.
- Chiba-kita IC: (35.67100, 140.11910) → nearest Run #149 node 41,210; snap distance 8.41 m.
- Haversine straight-line distance between the representative coordinates: 5.673330 km.

| Directed graph diagnostic | Run #138 | Run #149 |
|---|---:|---:|
| Makuhari → Chiba-kita shortest distance | 6.929928 km | 6.929928 km |
| Makuhari → Chiba-kita fastest-edge-time estimate | 8.378297 min | 8.378297 min |
| Chiba-kita → Makuhari shortest distance | 18.839969 km | 18.839969 km |

The same OD graph costs survived the fresh 2026-12-17 PBF rebuild even though the regional graph gained 49 nodes and 9 directed edges. This is a useful stable regression fixture for this specific OD, but it does not prove the entire graph or all destinations are unchanged.

Method: Dijkstra over the directed CSR graph. When multiple directed edges share the same source/target node pair, the graph diagnostic retains the minimum edge-length cost for the distance graph and the minimum edge length / speed cost for the fastest-edge-time graph; duplicate ways are not summed. Limitations: no turn restrictions, road-segment snapping, vehicle legality re-evaluation, traffic, signals or PWA runtime behavior. The fastest-edge-time estimate is not a driving ETA. Nearest-node coordinates are not verified road-entry snaps.


### Makuhari ↔ Chiba-kita OD under simulated highway exclusions

The same minimum-parallel-edge Dijkstra procedure was repeated after removing candidate highway classes from the Run #149 CSR and compacting active nodes.

| Scenario | Removed edges | Removed active nodes | Makuhari → Chiba-kita distance / time | Chiba-kita → Makuhari distance / time |
|---|---:|---:|---:|---:|
| Baseline | 0 | 0 | 6.929928 km / 8.378297 min | 18.839969 km / 16.499528 min |
| Remove `services` + `rest_area` | 2,454 | 1,186 | unchanged | unchanged |
| Remove `track` | 637,501 | 283,978 | unchanged | unchanged |
| Remove all listed anomaly candidates | 6,553 | 3,420 | unchanged | unchanged |

This OD pair does not use those removed edge classes on the selected minimum-cost distance/time routes. It is therefore a poor sole regression fixture for screening rural road classes: the same candidate removals leave this major-road OD unchanged while the separate rural POI matrix loses 14 destinations after track removal and one after services/rest_area removal.

This is a graph-only route-cost test. It cannot establish that excluded roads are legal, necessary, or safe to traverse, and it does not model turn restrictions, traffic, signals, or segment snaps.


## 11. Hybrid snap-aware endpoint route-cost simulation

To go beyond nearest-node POI routing, I combined:
1. The exact bundled `NaviOSMGraph.nearestSegments()` function and the exact compatibility predicate used by `NaviNavigation.routeFromSnaps()`, executed against the local Run #149 edge subgraphs described above.
2. Directed CSR Dijkstra from the origin's nearest graph node (`千葉` stop POI; 51.32 m snap) to each compatible goal candidate's directed edge start node, plus the corresponding partial edge cost `km × t` for distance and `km / speed × 60 × t` for time.
3. Exact OSM `way_id` / `highway` mapping for every path edge, so area-feature edge usage can be identified.

This is **not** a full production navigation run: the start remains a nearest-node approximation; the full production JS graph / `routeFromSnaps()` / `NaviRouter.findPath()` was not loaded; and turn restrictions, access-purpose rules, traffic, barriers and vehicle dimensions are not applied. It is a more realistic endpoint test than the nearest-node-only Dijkstra tables above, but it remains a diagnostic simulation.

### Baseline candidate and route results

| POI | Selected goal candidate | Snap distance | Dijkstra distance / fastest-edge time | Area-feature edges on shortest / fastest path |
|---|---|---:|---:|---|
| `守谷SAやさい村` | internal `service` way `1593955845` | 19.70 m | 46.098 km / 54.243 min | `services` way `386409266`: 8 / 8 |
| `有野実苑オートキャンプ場` | `residential` way `122640706` | 50.27 m | 28.985 km / 34.258 min | none / `rest_area` way `444687410`: 1 |
| `見晴らしのくつろぎデッキ` | `residential` way `590329463` | 13.96 m | 21.219 km / 19.014 min | none / `rest_area` way `444687410`: 1 |
| `佐原PA展望台` | one-way `motorway_link` way `454396645` | 25.31 m | 67.680 km / 46.796 min | `rest_area` way `444687410`: 10 / none |

For the 佐原PA展望台 candidate set, the nearest perimeter candidate on way `432545646` is 20.78 m from the POI, but the motorway-link candidate on way `454396645` is 25.31 m away and has a compatible projected snap. Under this Dijkstra endpoint-cost test, the ramp candidate is lower-cost than either rest-area perimeter direction, so it is selected. This is a key correction to the nearest-node-only result: the POI does have a plausible directed-ramp goal candidate in the production snap candidate list.

### What happens if `services` and `rest_area` perimeter edges are removed?

The graph was then rebuilt in memory without either class, and the local nearest-segment candidates were recomputed from the remaining edges. Results:

| POI | Selected goal candidate after removal | Snap distance | Distance / fastest-edge time | Change from baseline |
|---|---|---:|---:|---|
| `守谷SAやさい村` | internal `service` way `1593955845` | 19.70 m | 46.102 km / 54.581 min | +4.48 m / +0.338 min |
| `有野実苑オートキャンプ場` | `residential` way `122640706` | 50.27 m | 28.985 km / 35.678 min | 0 m / +1.420 min |
| `見晴らしのくつろぎデッキ` | `residential` way `590329463` | 13.96 m | 21.219 km / 25.351 min | 0 m / +6.337 min |
| `佐原PA展望台` | **mainline `motorway` way `172040793`** | 31.90 m | 67.941 km / 46.737 min | +261 m / -0.059 min |

The 佐原PA展望台 case is especially important: after removing the perimeter edges, the router's nearby snap candidates include both the one-way motorway link and the mainline `東関東自動車道` segment. In this endpoint-cost simulation, the mainline motorway candidate has the lower graph cost and is selected instead of the ramp. That may look like a reachable destination in a graph, but stopping on the motorway mainline is not a valid PA destination. The current distance/heading compatibility logic has no POI-area entrance relationship to prevent that candidate from being considered.

This shows why the area-edge problem cannot be safely fixed by deleting `services` / `rest_area` alone:
- leaving all perimeter edges can make the area boundary look like a drivable internal road;
- deleting all perimeter edges can make a nearby expressway mainline become the best POI snap;
- the correct solution must explicitly bind the PA/SA POI to its verified one-way access ramp and/or internal service roads, and exclude unrelated motorway mainline segments from that POI's goal-candidate set.

### Track-only removal in the same four endpoint model

With only `track` edges removed, the four POIs remained reachable through the same compatible endpoint classes. The Dijkstra estimates changed as follows:

| POI | Distance after track removal | Fastest-edge time | Baseline delta |
|---|---:|---:|---:|
| `守谷SAやさい村` | 46.108 km | 54.243 min | +10.07 m / 0 min |
| `有野実苑オートキャンプ場` | 29.180 km | 34.258 min | +195.10 m / 0 min |
| `見晴らしのくつろぎデッキ` | 21.354 km | 19.014 min | +134.55 m / 0 min |
| `佐原PA展望台` | 67.815 km | 46.796 min | +134.55 m / 0 min |

This four-POI subset alone does not show disconnections after track removal; the larger 181-record rural POI analysis still found 14 newly unreachable records. Different test scopes answer different questions and must not be conflated.

### Interpretation and limitations

- The exact production snap *candidate* function was executed, but the full production route search was not. Dijkstra used the nearest Chiba origin node and partial goal-edge cost; it does not reproduce the origin snap overlay, turn-state expansion, or turn restrictions.
- The local snap subgraph contains 17,106 nearby nodes and 35,411 directed edge records within a 0.02-degree window around the four POIs. It is intended to cover nearby snap candidates, not to replace a full 1.945-million-node runtime graph load.
- The example indicates an important risk: without POI-specific entrance metadata, a motorway mainline can be selected as a PA destination snap after area-perimeter edges are removed.
- Do not apply a global filter or a route snap change from this simulation alone. The next robust test should execute `routeFromSnaps()` / `NaviRouter.findPath()` on a memory-safe local graph fixture that includes the complete local road network and actual access restrictions, then validate the result against the full PWA router.


## Edge geometry / speed / flag integrity audit: Run #138 vs Run #149

The NAVICSR1 edge arrays were scanned independently for both fresh builds, including every directed edge record. This checks the binary values actually written after Float32 encoding.

| Metric | Run #138 | Run #149 |
|---|---:|---:|
| Directed edges | 4,173,284 | 4,173,293 |
| Non-finite edge lengths | 0 | 0 |
| Zero / negative edge lengths | 0 | 0 |
| Non-finite speeds | 0 | 0 |
| Zero / negative speeds | 0 | 0 |
| Shortest edge | 0.000009021485 km (9.02 mm) | 0.000009021485 km (9.02 mm) |
| Longest edge | 3.325835705 km | 3.325835705 km |
| Minimum speed | 2.6 km/h | 2.6 km/h |
| Maximum speed | 120 km/h | 120 km/h |
| Edges shorter than 1 m | 4,914 (0.117749%) | 4,916 (0.117797%) |
| Edges shorter than 2 m | 33,869 (0.811567%) | 33,869 (0.811565%) |
| Edges shorter than 5 m | 329,928 (7.905716%) | 329,941 (7.906011%) |
| Edges shorter than 10 m | 1,031,350 (24.713152%) | 1,031,366 (24.713482%) |
| Edges shorter than 25 m | 2,481,108 (59.452172%) | 2,481,140 (59.452811%) |
| Edges longer than 250 m | 16,549 | 16,549 |
| Edges longer than 500 m | 643 | 643 |
| Edges longer than 1 km | 23 | 23 |
| Edges longer than 2 km | 2 | 2 |

The 25 m threshold is descriptive, not a quality limit. OSM ways are split at mapped intersections and shape nodes, so short individual segments are common. Only the sub-1-m tail is treated as a review list; it is not auto-filtered.

### Exact shortest-segment outlier

The minimum-length pair was traced back to the packaged Run #149 schemaVersion 3 edge records:
- highway: `track`
- way ID: `119268939`
- name: absent
- OSM node pair: `5304778714` ↔ `1340121180`
- coordinates: (140.5827249, 35.7748609) ↔ (140.5827250, 35.7748609)
- edge length in JSON: 0.000009021485692 km (about 9.02 mm)
- direction: both directions emitted
- assigned speed: 25 km/h fallback

This is a real positive-length record from the packaged graph, not a zero/NaN value. It is suspiciously short and merits a source-PBF geometry review, but one example is not enough to infer a general builder defect. The same minimum Float32 length is present in Run #138. The way is a `track`, so it should be considered together with the vehicle-eligibility audit rather than used as a reason for global short-edge pruning.

### Speed distribution and flags

Run #149 speed values present in the CSR:
- 2.6 km/h: 2 directed edges
- 8 km/h: 54
- 10 km/h: 484
- 15 km/h: 714,283
- 20 km/h: 4,541
- 25 km/h: 1,924,104
- 30 km/h: 870,611
- 35 km/h: 328,637
- 40 km/h: 151,541
- 45 km/h: 5,665
- 48.2802 km/h: 372
- 50 km/h: 95,725
- 60 km/h: 32,248
- 70 km/h: 38,227
- 80 km/h: 3,379
- 90 km/h: 387
- 100 km/h: 2,560
- 120 km/h: 473

Run #149 edge flag bit counts, using the documented NAVICSR1 masks (toll=0x0001, bridge=0x0002, tunnel=0x0004):
- toll bit set: 20,265 directed edges;
- bridge bit set: 29,458;
- tunnel bit set: 6,013;
- reserved bits 3–15 set: 0.

Counts can overlap because a flagged edge may be both toll + bridge or toll + tunnel. The complete observed flag values are 0, 1, 2, 3, 4 and 5 only. Run #138 values were toll 20,265, bridge 29,460, tunnel 6,011, reserved bits 0.

Interpretation:
- Float32 conversion introduced no non-finite or non-positive edge distance/speed values in either build.
- Edge-length distribution is almost unchanged; the sub-1-m tail changed by only +2 directed edges.
- Flag counts changed by only two bridges and two tunnels; reserved flag bits remain zero.
- This is a binary data-integrity audit, not a road-legality check. It does not prove that every 25 km/h fallback or every short `track` segment is appropriate for passenger-car routing.
- No edge was removed or modified as a result of this inspection.


## Ten-IC directed OD matrix and a PA/track path anomaly

A broader baseline was built using ten Run #149 package POIs with `category=motorway_junction`. Each POI coordinate exactly matched a node in the CSR graph (0.00 m nearest-node snap for all ten). The OD matrix contains all 90 directed non-self pairs.

Anchors:
- 千葉北IC, 佐倉IC, 成田IC, 船橋IC, 柏IC
- 市原IC, 東金IC, 木更津JCT, 君津IC, 富浦IC

Method: Dijkstra on the directed CSR graph. Parallel edges sharing the same source/target pair are reduced to the minimum edge length for shortest-distance routing and independently to the minimum edge length/speed cost for fastest-edge-time routing.

Summary:
- Reachable directed OD pairs: 90 / 90.
- Straight-line to shortest-graph-path detour ratio: minimum 1.076, median 1.261, P95 1.963, maximum 2.270.
- The fastest-edge-time median across these directed pairs is 40.25 min; this is not a driving ETA.
- The largest detour ratio is 千葉北IC → 佐倉IC: 26.055 km graph distance vs 11.479 km straight-line, ratio 2.270. Reverse 佐倉IC → 千葉北IC is 18.851 km.

### Exact shortest path for 千葉北IC → 佐倉IC

- Origin and destination are motorway-junction POIs that snap exactly to their corresponding CSR nodes (0 m).
- Shortest distance: 26.054739 km; fastest-edge-time estimate: 15.477795 min.
- Shortest path: 419 nodes / 418 directed edges.
- Highway classes on that shortest path:

| highway | directed edges | summed edge length |
|---|---:|---:|
| motorway | 259 | 22.286 km |
| motorway_link | 52 | 1.282 km |
| residential | 49 | 1.251 km |
| unclassified | 37 | 0.814 km |
| tertiary | 9 | 0.178 km |
| track | 11 | 0.230 km |
| rest_area | 1 | 0.013 km |

The shortest path leaves the Higashi-Kanto Expressway at Shisui PA (outbound), traverses the closed PA perimeter way `444687410` (one edge), then uses residential/unclassified roads and `track` way `590937550` (11 consecutive edges) before returning via a motorway link and rejoining the expressway. The PA way is the feature `highway=rest_area` named `酒々井PA (下り)`.

An in-memory re-run removed all `track`, `rest_area`, and `services` edges:
- The OD remained reachable.
- Shortest graph distance increased from 26.054739 km to 26.203327 km (+0.148588 km, about +149 m).
- Fastest-edge-time estimate remained 15.477795 min.
- The alternate shortest path contained only motorway (283 edges, 24.221 km), motorway_link (96 edges, 1.962 km), and tertiary (2 edges, 0.020 km).

This shows that the PA/track edges create a suspicious shortcut candidate in the distance graph but are not the sole reason the graph distance is high; a nearly equal alternative exists without them. It would be incorrect to claim that deleting these classes fixes the entire detour.

Other high-detour pairs in the same 10-IC matrix:
- 東金IC → 市原IC: 47.116 km vs 21.465 km straight line; ratio 2.195; the selected shortest path contains 23 `track` edges.
- 千葉北IC → 市原IC: 42.731 km vs 19.687 km straight line; ratio 2.171; the selected shortest path contains 24 `track` edges.
- 木更津JCT → 君津IC: 12.974 km vs 6.057 km straight line; ratio 2.142; this selected shortest path contains only motorway and motorway_link edges.

### PA access cross-check

The referenced feature `way/444687410` is independently identified as Shisui PA outbound on the Higashi-Kanto Expressway. Public access information says this PA has no general-road entrance and serves the outbound carriageway only:
- Rurubu Kids, access/facility notes: https://kids.rurubu.jp/article/sapa/80065481/
- Rest Areas Japan, Shisui PA outbound: https://restareasjapan.com/ja/chiba/shisui-pa-outbound/
- OSM feature reference: https://mapcarta.com/W444687410

This makes the graph path's use of the PA perimeter as a connector to local residential/track roads a strong candidate for source-geometry / entrance-connectivity review. It is not enough to prove the production PWA will issue that route: this Dijkstra analysis does not apply turn restrictions, road-segment snap candidate selection, entry direction, traffic or the production router's A* state.

### Engineering implications

1. Keep `services` / `rest_area` perimeter edges out of the general road network unless the feature is independently verified to be a vehicle road; preserve the feature for POI display/search.
2. Preserve real access-link and internal service roads where the access is valid; do not globally delete `track` or `service`.
3. Add IC/PA/SA OD fixtures where endpoints are actual motorway-junction or road-access nodes. For area POIs, use verified entrance candidates rather than the nearest boundary segment.
4. Extend route regression reports to include path highway-class composition, named way IDs, snap distances, and turn restriction application status—not only distance and time.
5. Treat the observed detour ratios as graph-only baselines and investigate top cases before making any production route-policy change.

No production filter, router, schema or endpoint-snap behavior is changed by this analysis.


### Compiled turn-restriction check on the 千葉北IC → 佐倉IC path

The exact 418-edge minimum-distance path was reconstructed from the Run #149 CSR, with its way-index table mapped back to the packaged schemaVersion 3 OSM `way_id` values. Its 417 internal via-node transitions were then checked against all 610 compiled via-node turn-restriction records using the production router's current `transitionAllowed()` semantics (including `no_*`, `only_*`, same-way U-turn checks, and the multiple-`only` OR rule).

Result:
- Path internal transitions examined: 417.
- Matching compiled restriction rows at any path transition: 0.
- Matching `no_*` rows: 0.
- Matching `only_*` rows: 0.
- Violating transitions against the compiled restrictions: 0.

Therefore the PA perimeter / `track` shortcut is **not blocked by any of the via-node turn restrictions currently compiled into the package**. The current schemaVersion 3 turn-restriction array does not prevent this exact graph path.

This is a limited but useful conclusion. The source PBF contains unsupported via-way, conditional, and other unsupported restrictions; those are not encoded in the current package. The check also does not apply road-segment endpoint snapping, the production A* search, vehicle access-purpose semantics, or real-world PA entrance rules. It does not prove that the PWA will issue this exact path, nor that the path is physically or legally drivable. It does show that simply relying on the currently compiled via-node turn restrictions will not eliminate this candidate shortcut.

No turn restriction, route behavior, or source data was changed.


### Turn-aware confirmation and shortest-vs-fastest distinction

The preceding ten-IC table is explicitly a relaxed Dijkstra baseline with no turn restrictions. A separate edge-state A* rerun that applies the current router's compiled via-node turn rules is now documented in `docs/RUN149_TURN_AWARE_IC_OD_AUDIT.md`.

For 千葉北IC → 佐倉IC, the turn-aware **shortest-distance** search reproduces the same 26.054739 km edge-instance path shape and confirms zero compiled turn-restriction violations. That shortest-mode path includes one `rest_area` edge on Shisui PA outbound way `444687410` and eleven `track` edges on way `590937550`.

The **fastest-mode** path is a different route: 26.2033 km with a 15.477795-minute edge-time cost, using 283 `motorway` edges, 96 `motorway_link` edges and 2 `tertiary` edges. It does not use the PA perimeter or `track` way. The shortest-path edge-time sum (19.1407 min) is not the fastest-mode cost; these are different paths.

The exact road-class composition above is taken from an edge-instance CSR A* path, not inferred by looking up one arbitrary JSON edge for each node pair. The graph contains parallel edges for some node pairs, so a node-pair-only lookup can select a different `way_id` / `highway` record on a tie. The edge-level harness is still not the production JavaScript router end-to-end; equal-cost tie selection may differ.

The other turn-aware IC reruns and the separate same-way U-turn loophole are recorded in the dedicated document. Do not interpret the relaxed 90-pair Dijkstra matrix as turn-legal route guidance or a PWA output.
