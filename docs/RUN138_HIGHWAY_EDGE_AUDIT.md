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
