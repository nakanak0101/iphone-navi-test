# Run #138 Makuhari Station → Chiba-kita IC structural OD audit

Status: directed-graph diagnostic only. This is not the production PWA route result and not an iPhone test.

## Input graph

- Source workflow Run: `49703370871`
- Nodes: `1,944,978`
- Directed edges: `4,173,284`
- Source routing gzip SHA-256: `3864005fa647c5bbfc422cc19df4c3841938bc20ef12a1e590c66796fe4668a6`
- NAVICSR1 binary SHA-256: `748476d0c721af27c42b7c62825df6b3f40a8a95fce0e53518a31fc594bc0a82`

## Anchor coordinates and snapping

The station reference point is the Makuhari Station building coordinate (35.65938, 140.05795) reported by [Mapcarta](https://mapcarta.com/W164025750). The Chiba-kita IC reference point is (35.6710, 140.1191), published by [NIPPON ATLAS](https://nippon-atlas.com/en/ic/49b7cdca/), which attributes location data to MLIT National Land Numerical Information.

| Anchor | Reference coordinate (lat, lon) | Nearest CSR node index | Approx. snap |
|---|---|---:|---:|
| Makuhari Station | 35.65938, 140.05795 | 1,932,609 | 47.83 m |
| Chiba-kita IC | 35.67100, 140.11910 | 41,226 | 8.40 m |

Snap distance uses a local tangent-plane approximation to the nearest graph-node coordinate. It is not a nearest road-segment snap and does not represent a verified vehicle entrance.

## Directed graph results

| Metric | Result |
|---|---:|
| Straight-line distance | 5.67333 km |
| Directed shortest distance | 6.92993 km |
| Detour ratio | 1.22149 |
| Directed fastest-time estimate | 8.37830 min |
| Reverse directed shortest distance (IC → station) | 18.83997 km |
| Nodes on the shortest-distance predecessor path | 202 |

The graph contains a directed path from the station snap to the interchange snap. The reverse direction is much longer in this graph, consistent with possible one-way-network asymmetry; it needs road-level review before any conclusion about whether that asymmetry is correct.

## Method and limitations

The CSR `node_edge_offsets`, `edge_target`, `longitude_e7`, `latitude_e7`, `edge_length_km`, and `edge_speed_kmh` sections were used directly. SciPy sparse directed Dijkstra was run using edge length for shortest distance and `length / max(speed, 5 km/h) × 60` for the fastest-time estimate. A second directed run started at the IC snap to measure reverse reachability.

Important limits:
- This is graph-level Dijkstra, not the app's `router.js` / `navigation.js` output.
- Turn restrictions were not applied in this calculation. Therefore, the reported distance and time are structural lower-bound-style diagnostics; a turn-compliant path may be longer or unavailable.
- The CSR binary has no `highway` labels, so this route cannot prove every traversed edge is an ordinary passenger-car road.
- Parallel directed arcs are preserved in the CSR input; SciPy's sparse Dijkstra selects the minimum duplicate-arc weight for this shortest-path calculation.
- The IC coordinate is an interchange representative point, not a verified ramp or carriageway entrance.
- The time value uses OSM-derived graph speed values, not live traffic, and must not be presented as an ETA.

## Interpretation

This measured graph check does not reproduce an extremely long Makuhari → Chiba-kita path: a short directed graph path exists between the chosen node snaps. If the PWA displays a materially longer route for equivalent anchors, investigate the PWA's segment snapping, direction handling, A* heuristic, turn-state expansion, and selected start/end candidates against these node IDs and snap distances.

Do not change the production routing algorithm or remove graph nodes based on this single check. The next test should compare the same exact coordinates and snap candidates through the production router, then run the same OD in reverse and across the agreed anchor set.
