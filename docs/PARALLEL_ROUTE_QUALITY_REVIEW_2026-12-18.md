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
