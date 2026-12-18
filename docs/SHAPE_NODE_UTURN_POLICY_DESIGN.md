# Shape-Node Immediate U-turn Policy Design

Status: proposal and test contract only. This document does not change the production JavaScript router, schemaVersion 3 graph, CSR format, or route output.

## Defect observed in Run #149

The Run #149 turn-aware IC OD audit found a route that avoids a compiled `no_right_turn` restriction by making an immediate same-way reversal at a degree-2 shape node:

1. Arrive at OSM node `1976125277` on motorway_link way `183089740`.
2. The direct outgoing motorway_link way `477487035` is prohibited by a compiled `no_right_turn`.
3. The route instead travels 24.970315 m along trunk way `23334877` to node `10128246909`.
4. It immediately reverses along the same way for 24.970315 m to node `1976125277`.
5. It then exits via the motorway_link way that was prohibited as a direct transition.

Node `10128246909` has exactly two unique adjacent nodes in the compiled regional graph and both incident directed edges belong to the same trunk way `23334877`. It has no other compiled exit. It is a geometry/shape node, not a junction. The route makes a 180-degree reversal after only 25 m to evade a turn restriction.

The current JavaScript `NaviRouter.transitionAllowed()` was invoked directly:
- with no matching turn restriction, a same-way immediate reversal is allowed;
- with an explicit `no_u_turn` restriction for the same via/from/to transition, it is rejected.

The ten-IC turn-aware rerun found this pattern on 木更津JCT-origin paths to 君津IC and 富浦IC. All explicitly compiled via-node turn rows were respected, but this U-turn bypass remained possible.

## What should count as an immediate reversal

A candidate immediate reversal is a transition where:
- the route arrived at the current via-node from node A;
- the next edge returns to the exact same node A;
- the incoming and outgoing edges refer to the same OSM `way_id`;
- the outgoing edge is the reverse directed counterpart, not merely a different edge that happens to share a road name.

Do not classify every same-way transition as a U-turn. Continuing forward on the same way is normal. The reverse target must equal the previous node / prior edge endpoint.

## Conservative shape-node classification candidate

A node is a strong shape-node candidate when all of the following are true:
- it has exactly two unique adjacent graph nodes;
- all incident routable edges at that node belong to the same OSM `way_id`;
- there is no separately mapped intersecting road/way;
- it is not tagged as a turnaround feature such as `highway=turning_circle` or `highway=turning_loop`;
- no explicit OSM turn restriction grants a U-turn at that transition.

For such a node, an immediate reversal on the same way should be blocked as a routing transition. A node with three or more unique adjacent nodes, or multiple incident way IDs, is an intersection candidate and must not be blocked merely because the route reverses on the same way. That does not mean the U-turn is always legal there: explicit `no_u_turn` / `only_u_turn` restrictions still have priority.

A degree-1 dead-end is intentionally outside this initial shape-node rule. Cul-de-sac and origin/goal behavior need a separate policy rather than being changed accidentally by a degree-2 shape-node patch.

## Turnaround exceptions and precedence

Suggested decision order:

1. **Explicit prohibited relation wins.** A matching `no_u_turn` must block the reversal even at a turning circle or intersection.
2. **Explicit supported permitted U-turn relation may allow.** Only a relation whose direction, from-way, via-node and to-way match the edge transition is relevant.
3. **Mapped turning facility may allow.** `highway=turning_circle` and `highway=turning_loop` need to be represented in graph metadata or an indexed node feature table. Do not infer them from a node's shape alone.
4. **Normal intersection remains under explicit turn rules.** Multiple incident way IDs / a true junction are not a blanket ban.
5. **Degree-2 same-way shape reversal is blocked.**
6. **Degree-1 dead-end remains unchanged** until origin, destination, cul-de-sac and driveway cases are specified.

The order is a design proposal, not a claim that every OSM turnaround tag guarantees a legally permitted car maneuver. Access, one-way direction, barriers, vehicle profile and turn restrictions still apply.

## Required node data

The current schemaVersion 3 graph stores edge/way data and coordinates, but does not provide the router with a complete, precomputed node feature classification such as "degree-2 shape node", "turning circle", or "turning loop". The experimental CSR stores adjacency offsets and way IDs, but its default-off status must remain unchanged.

Possible low-cost build-time representations to measure:
- calculate unique adjacent-node count and distinct incident-way count from the graph once, then store only a compact bitset for candidate shape nodes;
- store turning-circle / turning-loop node IDs in a separate sparse side table;
- or calculate the predicate from adjacency on demand, if the runtime cost is acceptable.

Before choosing, measure payload bytes, decompression size, JS heap impact, extra lookup cost per expanded A* state, and iPhone Safari memory. Do not add a per-edge string or repeated node object.

Any optional metadata must preserve compatibility with existing schemaVersion 3 JSON.gz packages. If metadata is absent, the runtime must keep the existing behavior rather than silently assuming a node is a shape node.

## Synthetic contract matrix

A future implementation must test these cases:

| Case | Node topology / transition | Expected candidate behavior |
|---|---|---|
| Degree-2 shape node | Two unique neighbors; one incident way; reverse to previous node on same way | Block immediate reversal |
| Ordinary continuation | Same way, next node is not the previous node | Allow |
| Real multi-way junction | Three or more unique neighbors or multiple incident way IDs | Do not block solely for shape-node rule; enforce explicit turn relations |
| Explicit `no_u_turn` | Any topology, matching no-U-turn relation | Block |
| Explicit permitted U-turn | Supported matching relation, no conflicting no-U-turn | Allow |
| Turning circle | Node explicitly tagged `highway=turning_circle` | Candidate allow, subject to access/direction |
| Turning loop | Node explicitly tagged `highway=turning_loop` | Candidate allow, subject to access/direction |
| Degree-1 cul-de-sac | One unique neighbor | Keep current behavior until separate policy is defined |
| Route origin | No incoming edge state yet | Do not invent a reversal |
| Route goal | No outgoing edge transition required | Do not require a turnaround |
| One-way road | Reverse directed edge does not exist | No reverse transition to evaluate |
| Split / parallel OSM ways | Same node pair but different way IDs | Use the actual edge instance / way ID, not node-pair lookup |
| Grade-separated crossing | Geometrically crossing but not topologically connected | Do not classify as an intersection |
| Existing turn restriction | Shape-node predicate plus an explicit no/only relation | Turn restriction semantics and shape-node rule must not conflict silently |

## Path-level regression fixtures

At minimum, keep these real data fixtures from Run #149:
- 木更津JCT → 君津IC;
- 木更津JCT → 富浦IC;
- the same two pairs with the alternative route that avoids the 25 m same-way reversal;
- a valid turnaround POI at an explicitly tagged turning circle / turning loop;
- a cul-de-sac residential destination where a vehicle must enter the only connected road;
- a multi-way intersection with a U-turn that is explicitly prohibited;
- a multi-way intersection where a valid U-turn route is permitted by the supported data semantics.

For each fixture report:
- reachability;
- directed path edge IDs / way IDs;
- explicit turn restrictions matched or violated;
- immediate reverse count and node degree classification;
- route distance and fastest-edge cost;
- expanded states and A* duration;
- snap distance and endpoint type;
- payload size / extra node metadata bytes.

## Safety and compatibility guards

- Do not change production `transitionAllowed()` based on one observed route alone.
- Do not apply a global "no U-turn" rule.
- Do not block valid road-end / turning-circle / turning-loop / intersection maneuvers.
- Preserve exact OSM way identity when parallel edges connect the same node pair.
- Preserve the existing `only_*` and `no_*` rule handling; this policy addresses a separate immediate-reversal gap.
- Keep schemaVersion 3 JSON.gz authoritative and NAVICSR1 experimental/default-OFF.
- No changes to PWA routing, speed, road class filtering, Pages or Firebase deployment are part of this proposal.

## Decision

The Run #149 evidence supports adding a dedicated shape-node U-turn contract and evaluating a compact topology flag. It does not yet support a production patch. The next implementation should first add synthetic tests and exact edge-instance regression paths, then benchmark metadata size and A* expansion before any runtime behavior change.


## Run #149 narrow shape-node guard sensitivity (offline simulation only)

A temporary C++ edge-state A* harness applied the candidate predicate to the full Run #149 CSR graph:

`immediate reverse on same way AND exactly 2 unique undirected neighbours AND exactly 1 distinct incident way ID`.

The predicate identified 1,348,402 nodes in the 1,945,027-node graph. This is a broad topological candidate set, not proof that every node is a geometric shape point or that a U-turn is legally impossible there. It is only an experiment.

All 11 IC OD pairs were rerun in shortest and fastest modes (22 edge-instance paths total). Every pair remained reachable, and independent validation found zero compiled turn-restriction violations.

For the two affected 木更津JCT-origin routes:

| OD / mode | Current turn-aware result | Narrow shape-guard simulation | Delta |
|---|---:|---:|---:|
| 木更津JCT → 富浦IC, shortest | 50.0851 km / 36.8207 min / 798 edges | 50.6924 km / 37.3412 min / 808 edges | +0.6073 km / +0.5205 min |
| 木更津JCT → 富浦IC, fastest | 50.0851 km / 36.8207 min / 798 edges | 50.6924 km / 37.3412 min / 808 edges | +0.6073 km / +0.5205 min |
| 木更津JCT → 君津IC, shortest | 13.0239 km / 9.14131 min / 257 edges | 13.6311 km / 9.66181 min / 267 edges | +0.6072 km / +0.5205 min |
| 木更津JCT → 君津IC, fastest | 13.0239 km / 9.14131 min / 257 edges | 13.6311 km / 9.66181 min / 267 edges | +0.6072 km / +0.5205 min |

The original 24.97 m out-and-back at degree-2 shape node CSR index 4980 / OSM node 10128246909 disappears. However, the resulting routes make a same-way reversal further along trunk way 23334877 at CSR index 4987 / OSM node 462269644. That node is different: it has four unique neighbours and four incident way IDs:
- trunk way 23334877;
- primary way 38947838;
- trunk way 333932346;
- residential way 533709151.

The narrow predicate intentionally does not classify this node as a shape node. The route has moved its U-turn from a non-junction shape node to a multi-way intersection. This is a more plausible physical turnaround location, but the available graph has no verified turning-circle/turning-loop tag or traffic-sign evidence for that specific U-turn. **Do not claim that the intersection U-turn is legally permitted.** It needs separate OSM node-tag / junction geometry / local traffic-rule review.

The guard had no effect on the other nine OD pairs (18 shortest/fastest results). All 22 route paths remained reachable and had zero compiled explicit turn-rule violations.

Performance note: this temporary C++ offline harness completed the 22 queries in 20.02 seconds and used 314,728 KB maximum resident memory. That includes building graph-wide topology tables in a desktop process; it is not a measurement of production JavaScript runtime, Safari heap, iPhone RAM, or an optimized compact-bitset implementation.

Interpretation:
- This is evidence that a degree-2 / single-way immediate-reversal guard can remove the specific shape-node detour in this fixture without disconnecting these 11 IC pairs.
- It does not prove the rule is safe across all routes, cul-de-sacs, driveways, parking areas, alleys, turning circles, or legal U-turns.
- The guard only relocates the immediate U-turn to a multi-way intersection in the two affected route fixtures. A more complete policy may need destination-aware intersection turnaround rules or verified OSM turn semantics.
- Keep this as a measurement-only sensitivity result. No production `transitionAllowed()`, router, schemaVersion 3 payload, CSR format or PWA route behavior was modified.
