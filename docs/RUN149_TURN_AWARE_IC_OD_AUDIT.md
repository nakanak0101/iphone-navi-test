# Run #149 Turn-Aware IC OD and Immediate U-turn Audit

## Scope and method

This is an offline graph diagnostic against the fresh Run #149 (2026-12-17) Chiba NAVICSR1 graph. It is not an iPhone/Safari run and it does not call the production `NaviRouter.findPath()` end-to-end.

Ten motorway-junction POI anchors were used: 千葉北IC, 佐倉IC, 成田IC, 船橋IC, 柏IC, 市原IC, 東金IC, 木更津JCT, 君津IC, 富浦IC. Each snap was exactly 0.00 m to its corresponding CSR node. There are 90 directed non-self OD pairs.

Two stages were run:

1. **Relaxed baseline:** Dijkstra on a node-pair graph where parallel directed edges were reduced to minimum distance and minimum edge-time costs, without turn restrictions.
2. **Turn-aware rerun:** an edge-state A* harness over the original individual CSR edge records, using the current JavaScript router's same turn transition semantics:
   - state retains incoming edge / way and the node it came from;
   - compiled `no` and `only` restrictions are checked at each via-node;
   - multiple matching `only` rows use the current router's OR behavior;
   - shortest cost is edge km; fastest cost is `km / max(5, speed) × 60`;
   - the heuristic lower bounds were computed from the CSR edge geometry and speeds (`minLengthRatio=0.99999994047565877`, `maxEffectiveSpeed=120.00000671990517`).

This harness mirrors the current `NaviRouter.transitionAllowed()` rule logic and cost/heuristic model, but its heap/state implementation is not the production JavaScript runtime. Equal-cost parallel-edge tie selection may therefore differ. The route costs and transition checks are graph-level results, not proof of real-world legal access.

The CSR contains 598 compiled via-node turn rows. Via-way and conditional restrictions are not encoded in NAVICSR1; other source restrictions excluded by the builder are outside this diagnostic.

## Relaxed baseline: turn-restriction violations

Across the 90 shortest-distance baseline paths, 185 compiled restriction transitions were examined. The selected relaxed paths included **11 prohibited transitions across 10 directed OD pairs**:
- nine origins travelling to 富浦IC;
- 木更津JCT → 君津IC.

The violations belong to two exact compiled restriction records:

### 1. `only_right_turn` near the 富浦IC-bound route

- Via OSM node: `1868714538`
- Approximate coordinate: (139.8306223, 35.1712715)
- Incoming way: `600376028` (`motorway_link`)
- This approach's allowed `only` target: way `1067463599`
- Relaxed baseline instead selected outgoing way: `1067463598` (`motorway_link`)
- There is a separate `only_right_turn` relation from way `131860942` to way `1067463598` at the same via-node; that is a different approach.

This was observed on the relaxed path to 富浦IC for seven origins directly, and also appears in the 木更津JCT / 君津IC origin cases.

### 2. `no_right_turn` at the 木更津JCT → 君津IC interchange-side connector

- Via OSM node: `1976125277`
- Approximate coordinate: (140.0018866, 35.3861341)
- Prohibited transition: incoming way `183089740` (`motorway_link`) → outgoing way `477487035` (`motorway_link`)
- The same transition appeared in the relaxed paths 木更津JCT → 君津IC and 木更津JCT → 富浦IC.

These are restrictions present in the compiled CSR, not speculative restrictions inferred from road class.

## Turn-aware rerun of the ten affected OD pairs

The edge-state A* harness reran both shortest and fastest mode for the ten affected OD endpoints. All ten pairs remained reachable. The 20 resulting paths were independently checked against all applicable compiled CSR turn rows: **zero prohibited transitions remained**.

| Directed OD | Relaxed shortest km | Turn-aware shortest km | Delta | Relaxed fastest min | Turn-aware fastest min | Delta |
|---|---:|---:|---:|---:|---:|---:|
| 千葉北IC → 富浦IC | 86.545549 | 86.552100 | +0.006551 | 63.897979 | 63.898000 | +0.000021 |
| 佐倉IC → 富浦IC | 91.596326 | 91.602900 | +0.006574 | 69.666825 | 69.666800 | -0.000025 |
| 成田IC → 富浦IC | 107.174813 | 107.181000 | +0.006187 | 78.604423 | 78.604400 | -0.000023 |
| 船橋IC → 富浦IC | 95.149740 | 95.156300 | +0.006560 | 72.889494 | 72.889500 | +0.000006 |
| 柏IC → 富浦IC | 119.839941 | 119.846000 | +0.006059 | 98.511045 | 98.511000 | -0.000045 |
| 市原IC → 富浦IC | 64.773214 | 64.779700 | +0.006486 | 46.050212 | 46.050200 | -0.000012 |
| 東金IC → 富浦IC | 90.560628 | 90.567200 | +0.006572 | 67.188575 | 67.188600 | +0.000025 |
| 木更津JCT → 富浦IC | 50.028648 | 50.085100 | +0.056452 | 36.777850 | 36.820700 | +0.042850 |
| 君津IC → 富浦IC | 37.054720 | 37.061300 | +0.006580 | 27.679351 | 27.679400 | +0.000049 |
| 木更津JCT → 君津IC | 12.973928 | 13.023900 | +0.049972 | 9.098499 | 9.141310 | +0.042811 |

The fastest-route cost changed materially only for the two 木更津JCT-origin pairs: +0.0428 min (about 2.57 seconds). For the other eight, the differences are below 0.00005 min and reflect output precision. Shortest distance increased for every affected pair because the relaxed baseline had admitted a forbidden transition.

## Separate issue: same-way immediate U-turn bypasses a no-right-turn restriction

The turn-aware rerun removes explicit restriction violations, but it reveals a second gap in the current router transition policy.

For 木更津JCT → 君津IC and 木更津JCT → 富浦IC, the route avoids the prohibited direct turn at node `1976125277` by taking a short two-way trunk segment and immediately reversing along the same way:

1. Arrive at OSM node `1976125277` on motorway-link way `183089740`.
2. The direct transition to motorway-link way `477487035` is tagged `no_right_turn`.
3. Instead, the route enters trunk way `23334877` to OSM node `10128246909` (CSR node index 4980; coordinate 140.0016320, 35.3862198).
4. It immediately returns along the same trunk way `23334877` to node `1976125277`.
5. It then leaves via motorway-link way `477487035`.

The two trunk edges are each 0.024970315 km (about 24.97 m), adding approximately 49.94 m to the route.

Node `10128246909` (CSR index 4980) has exactly two directed edges in the regional graph, both on trunk way `23334877`, one in each direction. It has no other connected exit in the compiled graph. This is a degree-2 shape node, not a mapped intersection or a turning-circle node.

The current JavaScript `NaviRouter.transitionAllowed()` was checked directly:
- With no explicit turn restriction at that via-node, a same-way immediate reversal (`incomingWay=outgoingWay` and `outgoingTo=incomingFrom`) is allowed.
- An explicit `no_u_turn` record for the same transition is rejected.

Therefore the turn-aware reroute is free of the compiled `no_right_turn` violation but still exploits a likely non-physical / non-navigable U-turn at a degree-2 shape node. This is a **separate routing gap** from turn-restriction compilation. The current route search does not generally forbid same-way reversals unless OSM supplies an explicit U-turn restriction.

### Candidate direction for a safe future fix

Do not implement a blanket U-turn ban without regression work. Some dead-end roads and facilities require a valid turnaround, and OSM may explicitly map `highway=turning_circle`, `highway=turning_loop`, or a U-turn relation.

A later design should evaluate:
- rejecting immediate reversal on a degree-2 shape node on the same way unless there is explicit evidence of a permitted turning facility or turn;
- retaining valid turnarounds at real intersections / turning circles / turning loops;
- handling route starts and destinations on cul-de-sacs;
- preserving grade separation, one-way direction and existing `no_u_turn` / `only_u_turn` semantics;
- adding a synthetic regression where a `no_right_turn` cannot be bypassed by going 25 m down a degree-2 two-way road and reversing.

No production router, road filter, schemaVersion 3 package, or CSR format was changed by this audit.

## Shortest-vs-fastest route distinction for 千葉北IC → 佐倉IC

The turn-aware CSR search also clarifies the earlier PA / track path observation:

| Mode | Path distance | Edge-time estimate | Path classes |
|---|---:|---:|---|
| Shortest | 26.054739 km | 19.1407 min | motorway 259; motorway_link 52; rest_area 1; residential 49; unclassified 37; track 11; tertiary 9 |
| Fastest | 26.2033 km | 15.4778 min | motorway 283; motorway_link 96; tertiary 2 |

The turn-aware **shortest-distance** edge-instance path includes one edge from Shisui PA outbound `rest_area` way `444687410` and 11 edges from `track` way `590937550`. The **fastest** path for the same OD uses only motorway, motorway_link and tertiary edges; it does not use the PA perimeter or track way.

This is important: the earlier PA/track path is a shortest-mode graph candidate, not evidence that the default fastest-mode route will necessarily take that path. Path class and way details come from a CSR edge-state search; the JavaScript router may choose a different equal-cost parallel edge due to tie order, so this is not a claim of an exact PWA screen path.

## Decisions

1. Keep schemaVersion 3 JSON.gz authoritative and keep CSR default-off.
2. Do not change highway-class eligibility based on this audit.
3. Retain the compiled via-node turn restrictions; they correctly reject the direct prohibited turns when evaluated.
4. Add a separate U-turn-at-shape-node design/test before any runtime fix. The current transition logic's ability to reverse on a degree-2 two-way shape node is a plausible way to bypass a turn restriction.
5. For OD regressions, report both shortest and fastest modes, the actual edge-instance path, compiled turn restrictions, U-turns, and per-way/class ambiguity when parallel edges exist.
6. No iPhone Safari or real-device route output is claimed.


## Independent edge-instance path verification

After the initial ten affected OD reruns, the final Run #149 output was independently reloaded and checked against the CSR arrays and the matching routing JSON way-ID order.

The validator checked 22 edge-instance paths (11 directed OD pairs × shortest / fastest):
- exact origin and destination node;
- every consecutive edge target/source endpoint matches;
- every edge index maps to the expected CSR `way_id`;
- every applicable compiled via-node `no_*` and `only_*` row, using the current JavaScript router's `only_*` OR semantics.

Results:
- 22/22 paths passed endpoint and edge-continuity checks.
- 0/22 paths violated a compiled explicit turn restriction.
- Same-way immediate reversals at degree-2 shape nodes appeared only on the two 木更津JCT-origin pairs, in both modes:
  - 木更津JCT → 富浦IC, shortest and fastest;
  - 木更津JCT → 君津IC, shortest and fastest.
- All four reversals use the same trunk way `23334877` and the same shape node OSM `10128246909` (CSR node index 4980).

This is a second independent validation of the exact edge-instance paths. It confirms that the turn-aware harness respected the compiled via-node rules and isolates the remaining shape-node reversal as a distinct issue. It remains a C++ offline harness, not the production JavaScript A* runtime; equal-cost tie choices may differ on parallel edges.


## Direct execution of the archived production JavaScript `NaviRouter.findPath()`

To move beyond the C++ mirror, the exact Run #149 package's `js/router.js` was loaded in Node and its exported `NaviRouter.findPath()` was executed on the full Run #149 CSR arrays through a lazy graph adapter.

Input semantics:
- All 1,945,027 nodes, 4,173,293 directed edge records and 598 compiled via-node turn rows came from the exact Run #149 CSR binary.
- Node coordinates came from the CSR E7 arrays.
- Each yielded adjacency edge retained its exact CSR edge index, target, Float32 length, Float32 speed, toll flag and way-index identity.
- CSR turn from-way / to-way indexes were represented as the same stable string IDs on both the edge and turn-rule sides, preserving exact way identity.
- The graph adapter supplied the precomputed conservative heuristic bounds measured over the full graph.
- Start/goal were the exact motorway-junction node IDs used in the prior diagnostics; this bypasses POI snap selection and tests the route search itself.

Observed current JavaScript router results:

| OD / mode | JavaScript result | Edges | A* visited states | Runtime in this desktop Node harness |
|---|---:|---:|---:|---:|
| 木更津JCT → 君津IC, shortest | 13.023868 km / 9.141305 min edge sum | 257 | 3,639 | 212.6 ms |
| 木更津JCT → 君津IC, fastest | 13.023868 km / 9.141305 min | 257 | 2,698 | 130.2 ms |
| 木更津JCT → 富浦IC, shortest | 50.085119 km / 36.820656 min edge sum | 798 | 195,829 | 8.97 s |
| 木更津JCT → 富浦IC, fastest | 50.085119 km / 36.820656 min | 798 | 304,035 | 14.75 s |

All four JavaScript results contain the same immediate reversal:
- incoming edge arrives at CSR node `4980` from `4981`;
- outgoing edge returns to `4981`;
- both edges use CSR way index `307`, which maps to OSM trunk way `23334877`;
- exact edge IDs are `10395` then `10394`;
- CSR node `4980` maps to OSM node `10128246909` at (140.0016320, 35.3862198).

This is direct evidence that the unchanged JavaScript route-search function, not only the C++ harness, allows this shape-node U-turn under the current compiled turn rows.

Scope limitations:
- The JavaScript router function was executed directly, but the full PWA application, data manager, `NaviOSMGraph.nearestSegments()`, `NaviNavigation.routeFromSnaps()`, UI and actual Safari runtime were not executed. Exact node anchors bypass snapping.
- The graph object was backed by a lazy CSR adapter rather than by the standard schemaVersion 3 JSON object graph. It preserves the graph edge/turn semantics used by `findPath()`, but the adapter's performance is not a production runtime benchmark.
- A third query (千葉北IC → 佐倉IC) exceeded the 200-second harness time limit and produced no result; it is not reported as a JavaScript check here.
- The desktop Node timings are not representative of iPhone Safari.
- The C++ edge-state harness remains useful for the larger 22-path offline matrix; the JS confirmation above independently validates only the two Kisarazu-origin routes in both modes.

No production `router.js`, graph payload, schema, or route behavior was modified.
