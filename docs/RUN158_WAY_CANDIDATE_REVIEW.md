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
