# Run #158 Chiba way-candidate review summary

Updated: 2026-12-19 JST  
Source workflow: Run #158 (`50313478924`)  
Builder branch/head: `parallel/run155-way-level-candidate-audit-20261218` / `95407953a2d19fdb57c31b1ea0ffe0bf9399d9ea`

## 1. Provenance and scope

Run #158 completed successfully. Its build report records:

- `freshSourceBuild: true`
- PBF: `kanto-261217.osm.pbf`
- PBF date: 2026-12-17
- package workflow run ID: `50313478924`
- source commit embedded in package metadata: `acde11df4b8c5a2d440c9ac1fe615d6583d37255`
- region graph: 1,945,027 nodes, 4,173,293 directed edges, 90,734 POIs
- routing gzip: 77,434,953 B, SHA-256 `a7e68093cf0cffca1bb48cd95b02be726a8d7567ef268fed464ae381ce5b8561`
- PMTiles: 99,001,018 B, SHA-256 `3c37a7e8085256e31480f91c431722d3a6e812e27cb89a85f95b0adaa09c8c74`

The bounded audit scope is `regional_bbox_retained_ways_only`, selection rules version `v1`. It records candidate way IDs and metadata from the fresh source PBF. This report does not claim that every candidate became a routing edge, was used by an OD route, or is legally drivable.

## 2. Candidate counts

| highway value | candidate ways | reason counts (overlapping) |
|---|---:|---|
| track | 1,245 | nonsealed surface 887; tracktype grade3+ 452; purpose-limited access 10 |
| corridor | 488 | feature/non-road 488; purpose-limited access 2 |
| service | 475 | purpose-limited access 310; special subtype 131; closed-area geometry 34 |
| elevator | 89 | feature/non-road 89 |
| services | 57 | feature/non-road 57 |
| raceway | 50 | special-purpose access 50 |
| residential | 44 | purpose-limited access 44 |
| rest_area | 39 | feature/non-road 39 |
| bus_stop | 33 | feature/non-road 33 |
| platform | 29 | feature/non-road 29 |
| busway | 12 | implied bus-only access 12 |
| unclassified | 8 | purpose-limited access 8 |
| planned | 4 | not-yet-built highway 4 |
| tertiary | 4 | purpose-limited access 4 |
| tertiary_link | 3 | purpose-limited access 3 |
| yes | 2 | unknown highway value 2 |
| crossing | 1 | feature/non-road 1 |
| secondary_link | 1 | purpose-limited access 1 |

Reason counts overlap: a single way can have multiple review reasons. Do not add the reason counts to derive a unique-way total.

The audit sample cap is 1,000 per highway value. All 475 `service` candidates were exported; `track` has 1,245 candidates, of which 1,000 were exported and 245 were omitted by the cap. A truncated class is not a complete way-ID inventory.

## 3. Representative way-level examples

The links below open the exact OSM way IDs captured in the Run #158 report.

### Track: surface / tracktype are distinct signals

- [way 27356867](https://www.openstreetmap.org/way/27356867): `tracktype=grade3`, open way, 2 valid node references; review reason `tracktype_grade3_plus_review`.
- [way 32804655](https://www.openstreetmap.org/way/32804655): `surface=unpaved`, open way, 7 valid node references; review reason `nonsealed_surface_review`.
- [way 36471364](https://www.openstreetmap.org/way/36471364): `tracktype=grade1` and `surface=unpaved`; the surface review reason still applies even though the tracktype is grade1.

This confirms that a global `track` exclusion would conflate very different OSM conditions. Existing rural POI evidence also shows that track edges are important for reachability; do not apply a blanket filter.

### Service: access, subtype and geometry are separate

- [way 93203478](https://www.openstreetmap.org/way/93203478): `service=alley`, `access=destination`, `oneway=yes`; purpose-limited access review.
- [way 98727610](https://www.openstreetmap.org/way/98727610): `service=alley`, `motorcar=destination`; mode-specific access review.
- [way 96198032](https://www.openstreetmap.org/way/96198032): `service=drive-through`, `surface=asphalt`, `oneway=yes`; special service subtype review.

These are not interchangeable: some are destination-limited access roads, while others are special service layouts that need separate purpose/geometry analysis.

### Facility / non-road and implied-access candidates

- [way 62111068](https://www.openstreetmap.org/way/62111068): `highway=services`, closed, `area=yes`, 51 valid node references.
- [way 28127745](https://www.openstreetmap.org/way/28127745): `highway=rest_area`, closed, 23 valid node references; no explicit `area` tag in the sample.
- [way 58703403](https://www.openstreetmap.org/way/58703403): `highway=busway`, `oneway=yes`, no explicit access key in the sample.
- [way 363061172](https://www.openstreetmap.org/way/363061172): `highway=planned`, 12 valid node references; not-yet-built review.
- [way 110390473](https://www.openstreetmap.org/way/110390473): `highway=raceway`, `surface=asphalt`; special-purpose access review.

A closed facility outline or shared node does not establish a vehicle entrance. Even the separate PA/SA adjacency experiment only proves node-reference sharing; it does not prove a legal entrance or correct carriageway direction.

## 4. What is and is not established

Established by Run #158:

1. The source snapshot is fresh and its date is explicit.
2. The regional candidate audit reconciles through its workflow validation step.
3. Candidate counts, overlapping review reasons, sampled way IDs, endpoint node IDs, bounding boxes, and selected access metadata are recorded.
4. The fresh build retained the same headline graph dimensions as the prior baseline.

Not established by this artifact:

1. Whether each candidate way was emitted as one or more directed routing edges.
2. Whether each candidate was used in any route among the 90 IC/JCT OD pairs or 181 rural POIs.
3. Whether a facility way is a legal entrance or whether a destination-only road is appropriate for every route purpose.
4. Actual production-router route choices, iPhone GPS snapping, or road legality in the field.

## 5. Required next cross-check

Before changing any road eligibility or cost policy, join the way-level audit with route-level evidence and report, per affected OD/POI:

- candidate way ID and reason codes;
- whether that way exists in the emitted directed-edge set and in which direction;
- whether the route actually selected the way;
- start/end snap distances, route distance and straight-line detour ratio;
- one-way and compiled via-node restriction consistency;
- rural POI reachability before/after the candidate policy.

Keep `track` and `service` in the graph until that before/after route comparison is complete. Keep schemaVersion 3 JSON.gz authoritative and CSR/NAVICSR1 default-off.

## 6. Artifact reference

Run #158 uploaded `chiba-build-diagnostics` (Artifact ID `17236014067`, 149,198 bytes). It contains `diagnostics.txt`, `way-candidate-audit-status.json`, and `build-time.txt`. The audit status says `measured_fresh_source`. The diagnostics artifact has a 14-day GitHub retention window; this checked-in summary preserves the main measured counts and representative examples beyond that window.

## 7. Crosswalk: candidate way IDs versus the emitted routing graph

A separate streaming decoder was run against the Run #158 chiba-routing.json.gz. It iterated all 4,173,293 directed edge records and checked the way_id of every one of the 2,339 exported candidate samples. The decoder did not parse the full routing JSON into memory at once.

- Candidate sample IDs checked: 2,339
- Candidate IDs found in at least one emitted routing edge: 1,270
- Candidate IDs absent from emitted routing edges: 1,069
- Directed edge records attributed to those matched candidate ways: 20,491

| candidate class | sampled candidate ways | ways present in routing edges | emitted directed edges |
|---|---:|---:|---:|
| track | 1,000 | 708 | 10,600 |
| corridor | 488 | 108 | 438 |
| service | 475 | 284 | 3,104 |
| elevator | 89 | 9 | 80 |
| services | 57 | 46 | 1,744 |
| raceway | 50 | 39 | 3,056 |
| residential | 44 | 13 | 110 |
| rest_area | 39 | 18 | 710 |
| bus_stop | 33 | 15 | 166 |
| platform | 29 | 17 | 296 |
| busway | 12 | 1 | 1 |
| unclassified | 8 | 1 | 4 |
| planned | 4 | 4 | 52 |
| tertiary | 4 | 3 | 112 |
| tertiary_link | 3 | 2 | 8 |
| yes | 2 | 1 | 8 |
| crossing | 1 | 1 | 2 |
| secondary_link | 1 | 0 | 0 |

**Sampling caveat:** the track candidate class contains 1,245 ways in the build report, but only 1,000 IDs were exported because of the per-class sample cap. Its 708/1,000 result applies only to the exported sample; it is not a measured ratio for all 1,245 track candidates. Other classes in this table are fully sampled under the current cap.

This is an existence crosswalk, not route selection: an emitted edge may never be selected by any route. It does not prove legal access, physical passability, or that an edge is suitable for every journey purpose. Conversely, an absent candidate ID may have been intentionally excluded or may be absent for another compiler reason; this crosswalk alone does not classify why it was absent.

## 8. High-priority findings from the crosswalk and exact builder source

The exact Run #158 source-audit bundle was checked against its internal SHA-256 manifest. In tools/routing_rules.py the verified source has:

- EXCLUDED contains proposed but not planned.
- compile_way_segments() rejects only a missing highway, a highway in EXCLUDED, a rejected access_allowed(), or an unsupported one-way value before turning each consecutive coordinate pair into directed edge records. There is no general planned or area=yes rejection in that function.
- SPEED has defaults for common road classes and service, but not planned, rest_area, or services; speed_kmh() falls back to 25 km/h when no maxspeed or class default exists.

The following measured cases deserve a controlled policy review:

### A. All sampled planned ways became routable edge records

All four sampled highway=planned way IDs are present in the output graph, contributing 52 directed edge records, all tagged highway=planned and all assigned the 25 km/h fallback:

| OSM way ID | directed edges |
|---|---:|
| 1244084889 | 6 |
| 1338546031 | 2 |
| 1349712726 | 22 |
| 363061172 | 22 |

The candidate-audit rule flags these as not_yet_built_highway_review. The source currently excludes proposed, but not planned. OpenStreetMap Wiki's current highway=planned page redirects to highway=proposed and describes a route planned for construction before work has begun: [OSM Wiki: highway=planned](https://wiki.openstreetmap.org/wiki/Tag:highway%3Dplanned).

This is a high-priority, narrow candidate for a separate fail-closed builder regression: prove that planned is excluded while an unrelated existing highway=service and normal road classes remain unchanged. It is not applied in this review PR; the route-quality baseline must be rerun before accepting any builder change.

### B. Facility-outline ways are emitted as sequential road edges

The candidate crosswalk includes:

- [way 444687410](https://www.openstreetmap.org/way/444687410): closed highway=rest_area, 52 valid node references, 102 directed routing-edge records, all at 25 km/h fallback.
- [way 170351725](https://www.openstreetmap.org/way/170351725): closed highway=services, area=yes, 40 valid node references, 78 directed routing-edge records, all at 25 km/h fallback.

The Run #153 graph-only IC OD review separately reports that the 千葉北IC → 佐倉IC shortest path used one edge from rest_area way 444687410 and 11 edges from track way 590937550. That is a prior graph-only shortest-path result, not production JavaScript router output or legal/physical access validation. The way-ID crosswalk confirms 444687410 is still emitted in the Run #158 graph.

OpenStreetMap Wiki describes highway=services as a service-area feature and distinguishes the connecting motorway link and roads within the site (highway=service): [OSM Wiki: highway=services](https://wiki.openstreetmap.org/wiki/Tag:highway%3Dservices). The highway=rest_area documentation similarly distinguishes the rest-area place from its access link and internal parking aisles: [OSM Wiki: highway=rest_area](https://wiki.openstreetmap.org/wiki/Tag:highway%3Drest_area).

Do not blanket-exclude all closed ways or all services/rest_area ways. Some OSM polygon representations and dedicated area:highway semantics differ. The important distinction is between a mapped facility footprint and a verified road/entrance. A shared node is not enough to prove legal access or correct carriageway direction. The next test should inspect the actual OSM geometry, connecting *_link/service roads, route edge sequence and way IDs for each facility case.

### C. Unlisted road classes receive a 25 km/h fallback

The current source's SPEED table has no dedicated entry for planned, rest_area, services, busway, or raceway. The emitted crosswalk records 25 km/h on the four planned ways and on rest_area way 444687410 and services area way 170351725. A fallback speed is not, by itself, evidence that the underlying feature should be routable. Eligibility and speed policy must be reviewed separately.

## 9. Next safe implementation sequence

1. Add a synthetic builder test proving highway=planned is rejected, with no change to the current schemaVersion 3 fields or unrelated highway classes.
2. Run the existing 90 directed IC/JCT OD and 181 rural POI route-quality baseline before/after that narrow candidate only. Record every changed/lost route and candidate way ID.
3. Separately inspect closed services/rest_area candidate ways against their access links and service aisles. Do not combine this with the planned patch.
4. Keep track and ordinary service ways in the graph. Any change to purpose-limited destination/customers/delivery access requires an explicit trip-purpose model and a separate route-quality comparison.
5. Keep schemaVersion 3 JSON.gz authoritative, CSR/NAVICSR1 experimental and default-off. No production edge filtering or speed change is made by this document.

## 10. Independent reproducibility check (2026-12-20)

The Run #158 evidence was re-extracted from the original GitHub Actions artifacts and independently reprocessed in this session:

- Source workflow: Run #158 (50313478924), completed successfully.
- Original offline package artifact: iphone-navi-chiba-offline-package (Artifact ID 17236982648, 188,466,682 bytes).
- Extracted data/regions/chiba/build-report.json (2,486,142 bytes) and data/regions/chiba/chiba-routing.json.gz (77,434,953 bytes).
- Routing gzip SHA-256: a7e68093cf0cffca1bb48cd95b02be726a8d7567ef268fed464ae381ce5b8561 (matches the value recorded in this document).
- ZIP integrity check: passed; all 1,115 package entries readable.
- Build report confirmed freshSourceBuild=true, PBF kanto-261217.osm.pbf dated 2026-12-17, 1,945,027 nodes, 4,173,293 directed edges and 90,734 POIs.
- Candidate audit independently confirmed 1,245 track ways, 1,000 sampled and 245 truncated; all 475 service ways sampled; total candidate sample 2,339.

A separate Go streaming decoder was run directly over the extracted gzip. It did not materialize the full routing JSON in memory. Its results independently reproduce the crosswalk table and totals:

| Independent check | Result |
|---|---:|
| Directed edge records scanned | 4,173,293 |
| Candidate sample IDs | 2,339 |
| Candidate IDs present in emitted edges | 1,270 |
| Candidate IDs absent from emitted edges | 1,069 |
| Directed edges attributed to matched candidates | 20,491 |

The per-class values also matched the table in section 7 exactly, including track 708/1,000 (sample only), service 284/475, planned 4/4 and 52 edges, rest_area 18/39 and 710 edges, and services 46/57 and 1,744 edges.

This was a second independent verification of the existing measurement, not a new PBF build, not a route-selection test, and not legal/physical access evidence. The checked-in Go CLI test in PR #44 also passes all nine fixture tests on both push and pull-request CI runs (Run IDs 50563341646 and 50563345614).


## 11. PA/SA facility geometry and access-link follow-up

The Run #158 regional audit contains 39 sampled rest_area feature ways and 57 sampled services feature ways. Every sampled feature in those two classes is marked closedWay=yes. The report also provides exact candidate way IDs, valid-node counts, bounding boxes and the area tag snapshot, but it does not include full node-reference sequences for those ways or for every retained connecting road.

Representative verified candidate IDs and geometry metadata:

| highway | OSM way ID | closed | valid nodes | area tag |
|---|---:|---|---:|---|
| services | 62111068 | yes | 51 | yes |
| services | 170351725 | yes | 40 | yes |
| services | 168583438 | yes | 12 | yes |
| rest_area | 444687410 | yes | 52 | missing |
| rest_area | 28127745 | yes | 23 | missing |
| rest_area | 444687835 | yes | 35 | missing |

The original Run #158 PBF itself is not included in the offline package artifact. The build report records its provenance as kanto-261217.osm.pbf (2026-12-17), but only the compiled routing graph, candidate metadata, and builder-source audit are retained in the published artifacts. Consequently the full shared-node adjacency collector from PR #34 cannot be faithfully rerun against all retained source ways using the package alone.

The Run #158 emitted graph crosswalk remains useful for targeted inspection: rest_area way 444687410 generated 102 directed edge records, and services way 170351725 generated 78. This confirms their sequential geometry was compiled into routing edges, but it does not give their exact connection to motorway_link or service-road ways. No entry point, legal access, or physical passability conclusion is made here.

Next evidence required for the exact facility audit is the original dated PBF or a source-side artifact that includes the full node-reference sequences for all selected facility outlines and nearby retained road ways. With that input, rerun the PR #34 audit on Run #158 and then correlate each shared-node link with directed emitted edges and route sequences. Until then, do not filter closed service-area outlines or change any access policy.


## 12. Fresh Run #169 PA/SA topology-to-edge crosswalk (2026-12-21)

A fresh full source build was completed by PR #34 / Run #169 using the same pinned `kanto-261217.osm.pbf` (2026-12-17). The embedded `regionalFacilityAdjacencyAudit` was independently read from the exact Run #169 `build-report.json` and matched against the emitted `chiba-routing.json.gz` with a streaming Go decoder. The decoder scanned all 4,173,293 directed edge records without materializing the complete routing JSON object.

Source identity and graph counts:
- `freshSourceBuild=true`; source PBF `kanto-261217.osm.pbf` dated 2026-12-17.
- 1,945,027 graph nodes, 4,173,293 directed routing edges, 90,734 POIs.
- Facility feature ways: 96 (39 `rest_area`, 57 `services`).
- 25 facility outlines share retained-road OSM node IDs, representing 49 facility↔road Way pairs.

Crosswalk result:
| Evidence | Count |
|---|---:|
| Facility↔road topology pairs | 49 |
| Shared-road Ways found in emitted routing edges | 41 |
| Shared-road Ways absent from emitted routing edges | 8 |
| Distinct facilities with at least one matched edge Way | 21 |
| Directed edges attributed to the 41 matched Ways | 741 |
| Routing edge records scanned | 4,173,293 |

Matched road-way classes:
| Road class | Ways matched | Directed edges |
|---|---:|---:|
| service | 21 | 214 |
| motorway_link | 13 | 117 |
| track | 3 | 90 |
| residential | 2 | 4 |
| trunk | 1 | 52 |
| tertiary | 1 | 264 |

This adds a second evidence layer beyond shared-node topology: the road Way ID appears in the emitted edge set. It still does not show that the normal PWA router selected the edge, that the geometry is physically drivable, or that access is legal for every user/purpose.

Representative matched examples:
- 酒々井PA (下り), facility Way `444687410`: access-ramp Ways `43765344` and `444687408` emit 16 and 33 directed `motorway_link` edges respectively, each carrying `motorcar=designated` in the source audit. Two adjacent residential Ways `999882362` and `999882363` also emit two edges each, but the shared node is at a residential road endpoint and does not prove public access into the PA.
- 大栄PA (下り)/(上り), facility Ways `351309183` / `351309184`, each have two shared `motorway_link` Ways, all present in routing output.
- 道の駅とみうら 枇杷倶楽部, facility Way `234949774`, has three matched parking-aisle/service Ways (`320607991`, `320607997`, `320608000`) emitting 3, 8, and 10 edges, plus `track` Way `124672635` emitting 22 edges.
- 京葉市川PA (下り), facility Way `585183154`, has five matching road Ways: one `motorway_link` (5 edges) and four `service` Ways (2, 3, 11, and 9 edges).

Eight topology-linked candidate Ways are absent from the emitted edge set:
- 加平PA (下り), facility `250488075`: `250488078` (`motorway_link`), `250488079` (`service/parking_aisle`), `250488080` (`motorway_link`).
- 千代田PA (下り), facility `443282810`: `62162289` and `423592908` (both `motorway_link`).
- 千代田PA (上り), facility `443282841`: `61404154` and `423592915` (both `motorway_link`).
- 駒形PA (上り), facility `507858409`: `154971211` (`service` with `motorcar=designated`).

The build report separately counts 1,282 retained `motorway_link` Ways and 69,667 retained `service` Ways with zero compiled edges region-wide. Therefore, the eight absent facility-adjacent Ways are consistent with the builder's broader zero-edge disposition and are not automatically an audit defect. The current aggregate `sourcePbfDispositionCounts` records access/oneway/geometry rejections by class, but does not map the specific eight IDs to a unique rejection reason. More per-Way collector disposition tracing is required before assigning one.

No production route policy, highway eligibility, speed, access or facility polygon was changed by this crosswalk. Keep `SchemaVersion 3 JSON.gz` authoritative and `CSR/NAVICSR1` experimental/default-off. Do not blanket-exclude `rest_area/services` or closed facility ways based only on these data.


### Reproducibility tooling

The Run #169 PA/SA topology-to-edge crosswalk is now implemented as a separate diagnostic CLI in PR #44: `tools/audit_facility_way_edge_presence.go`. It reads the exact build report, requires a fresh `kanto-261217.osm.pbf` / 2026-12-17 source snapshot, validates the facility sample-limit accounting, and streams the routing gzip `edges` array once. It reports matched and absent facility↔road pairs separately, per-road-class directed edge counts, access/oneway metadata and any sample truncation.

Its 13 fixture tests cover source freshness and date, scope, report count consistency, facility sample cap/truncation, duplicate pairs within one facility, a road Way shared by different facilities, present/absent edges, edge-count reconciliation, missing edge arrays and corrupt gzip. Both GitHub Actions validations passed:
- Push Run #11: `50800467519`.
- Pull-request Run #12: `50800477674`.

The CLI tests use synthetic fixtures and do not rebuild the PBF. The 41/49 and 741-edge numbers above remain the separate fresh Run #169 measurement. The tool does not infer route selection or legal/physical access.
