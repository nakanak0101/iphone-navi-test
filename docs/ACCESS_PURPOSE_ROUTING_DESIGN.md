# Access-Purpose Routing Design (Proposal Only)

Status: design note; no runtime, builder, schemaVersion 3, or access-policy changes are included.

## Problem confirmed in the current source

The audited builder's `access_allowed()` returns one boolean. It chooses the first non-empty tag in this order:

`motorcar` → `motor_vehicle` → `vehicle` → `access`

Any one of `yes`, `permissive`, `designated`, `destination`, `delivery`, or `customers` returns true. The emitted schemaVersion 3 edge records do not retain the effective access value or a no-through restriction. The production JavaScript router therefore cannot distinguish public through-roads from destination/customer/delivery-only roads after loading.

OSM access semantics distinguish these values:
- `yes`: unrestricted access for the applicable mode.
- `permissive`: public access with the owner's permission.
- `destination`: local traffic only; through traffic is forbidden.
- `customers`: access is limited to customers/visitors of the associated facility.
- `delivery`: access is limited to delivery/supplier traffic.
- `designated`: requires mode/key context; it should not be treated as a generic synonym for unrestricted public access.

The current builder separately rejects any conditional access key because the offline router has no time-aware evaluator. That behavior remains unchanged by this proposal.

## Why a boolean allow/deny policy is insufficient

Simply removing `destination` and `customers` from the allow-set prevents illegal through shortcuts, but can also make a legitimate address or facility unreachable. A default passenger-car navigation route needs two different decisions:

1. May the route use this way as a general through-segment?
2. May the route enter this segment because the requested destination is located within the restricted-access area?

The access decision needs to depend on route endpoints, not just the edge's tags.

## Candidate route-state model

The production router already searches over a state rather than only a node: its current state includes `node`, `incomingWay`, and `incomingFrom` to enforce turn restrictions. A later compatible design could extend the state with the access-purpose component and the endpoint components.

Define:
- `S`: restricted-access component containing the start snap, or null.
- `G`: restricted-access component containing the goal snap, or null.

Candidate states:

- `PUBLIC`: travelling on generally accessible roads. The route has not originated inside a restricted component.
- `ENTERING_TERMINAL(G)`: the route entered the restricted component that contains the requested destination. It must remain within that component until the goal is reached.
- `STARTED_INSIDE(S)`: the origin snap belongs to a restricted component. The route may travel within S to reach a goal in S, or leave S once.
- `PUBLIC_AFTER_ORIGIN_EXIT(S,G)`: the route has left its restricted origin component. It may use public roads and, when G is a different non-null component, enter G as the final destination component. It may not re-enter S or enter any unrelated restricted component.
- `DELIVERY_PROFILE`: a trip-purpose option enabled explicitly by the user; never assumed by the ordinary passenger-car profile. Delivery roads still require endpoint-aware treatment rather than unrestricted through access.

Candidate transition constraints:

| Current state | Next edge | Candidate result |
|---|---|---|
| PUBLIC | public / permissive edge | allow; stay PUBLIC |
| PUBLIC | restricted destination/customer edge in G | allow only when the requested goal belongs to G; enter TERMINAL(G) |
| PUBLIC | restricted edge outside G | reject |
| PUBLIC | delivery-only edge | reject by default; under explicit delivery profile, allow only when the trip qualifies and the edge belongs to the terminal delivery destination component |
| ENTERING_TERMINAL(G) | edge in component G | allow; stay in G |
| ENTERING_TERMINAL(G) | public edge leaving G | reject, so a restricted destination component cannot become a through shortcut |
| STARTED_INSIDE(S) | edge in component S | allow; stay STARTED_INSIDE(S) |
| STARTED_INSIDE(S) | public edge leaving S | allow; transition to PUBLIC_AFTER_ORIGIN_EXIT(S,G) |
| PUBLIC_AFTER_ORIGIN_EXIT(S,G) | public / permissive edge | allow; stay in this state |
| PUBLIC_AFTER_ORIGIN_EXIT(S,G) | restricted edge in G, where G is non-null and G != S | allow; enter TERMINAL(G) |
| PUBLIC_AFTER_ORIGIN_EXIT(S,G) | edge in S or any other restricted component | reject |

Special endpoint cases:
- If S and G are both null, the route remains in PUBLIC and cannot use any terminal-only component.
- If S is non-null and G equals S, the route may reach the goal by staying inside S. Once it leaves S, it cannot re-enter S.
- If S is non-null and G is a different restricted component, the route may leave S, use public roads, and enter G only as its terminal destination.
- If S is non-null and G is null, the route may leave S once and then remain on public roads.
- If S is null and G is non-null, the route may enter G only at the end.

This prevents a path from using a destination/customer-only area as a shortcut between public roads, including the case where the origin starts inside a restricted component and the path later exits and re-enters it. It also allows a trip between two distinct restricted endpoints when both endpoints qualify, by exiting the origin component and entering only the goal component.

This table is a candidate only. It intentionally requires a defined component boundary: tagging a single edge as restricted is not enough when the destination road network includes connected internal service roads with different or missing access tags.

## Component-boundary problem that must be solved first

A restricted access segment may connect to several untagged internal roads. Conversely, two separate driveways may share a public junction node but lead to different restricted areas. A simple `edge.noThrough` boolean can therefore be insufficient.

Before implementation, the builder must determine how to assign a stable `accessComponentId` to all edges within one restricted terminal area. Candidate approaches to evaluate:

1. Connected components over only restricted edges. Simple, but may fail where internal roads omit repeated access tags.
2. Restricted-way plus connected internal-service-road grouping, clipped at the first public road boundary. More accurate, but needs tag and topology rules.
3. Preserve an explicit access-zone relation/area membership if represented in OSM. More authoritative when the source has complete relations, but coverage may be incomplete.

Any component compiler must record ambiguity and fail closed for unsupported conditions. It must not combine adjacent but legally distinct facilities merely because they share an OSM node.

## Compatibility strategy

- Keep schemaVersion 3 JSON.gz as the authoritative default until a complete design and test suite exists.
- Do not reinterpret existing schemaVersion 3 edges as unrestricted merely because access metadata is absent.
- Avoid attaching a new property to every edge unless payload and iPhone memory costs are measured. An edge boolean on millions of edges may materially increase the uncompressed JSON heap footprint.
- Prefer evaluating a compact per-way / per-component side table or a later explicit schema revision, but only after size, parse time, route time, and memory deltas are measured.
- If a new optional field is introduced, the existing V3 loader must continue to load older packages without it; absence of the field must not silently activate a different routing policy.
- Keep NAVICSR1 default-off. Its experimental binary will need exactly equivalent access semantics before it can be considered for runtime use.

## Required tests before any code change

Synthetic tests:
1. A public through-route that attempts to traverse a destination-only road between two public roads must be rejected.
2. A route whose goal is inside that same destination component may enter and stop there.
3. A route whose origin starts inside a destination component may leave to public roads.
4. A route may not enter a second restricted component after leaving its origin component.
5. Customer-only roads follow endpoint qualification, not generic pass-through.
6. Delivery-only roads are unavailable in the default profile and available only under an explicit delivery-purpose option.
7. Specificity precedence is verified for conflicting tags: `access=no + motorcar=yes`; `access=yes + motorcar=no`; `access=destination + motor_vehicle=yes`; and `access=yes + motorcar=destination`.
8. Conditional access remains excluded until a time-aware evaluator is implemented.
9. Turn restrictions remain enforced when the access state changes.
10. POI/endpoint snapping distinguishes a facility centroid or representative point from an actual entrance road.

Data-backed tests:
- Count effective access values by specificity key and highway class on the full source PBF.
- Count restricted ways and candidate access components inside the Chiba build boundary.
- Add OD pairs for through-roads, residential destinations, customer facilities, PA/SA access, and delivery destinations.
- Record Before/After reachable pairs, route length, fastest-edge-time estimate, node/edge counts, serialized payload size, gzip size, parse time, route-state expansion count, and iPhone physical-device memory.
- Verify that routing to PA/SA areas uses their actual access link/internal road, not the facility perimeter.

## External implementation references

- OpenStreetMap access key: https://wiki.openstreetmap.org/wiki/Key:access
- OpenStreetMap `access=destination`: https://wiki.openstreetmap.org/wiki/Tag:access%3Ddestination
- OpenStreetMap `access=delivery`: https://wiki.openstreetmap.org/wiki/Tag:access%3Ddelivery
- OpenStreetMap `access=customers`: https://wiki.openstreetmap.org/wiki/Tag:access%3Dcustomers
- Valhalla access/no-through tagging: https://github.com/valhalla/valhalla/blob/master/docs/mjolnir/osm2mim.md

## Decision

Do not change `ALLOWED`, emitted edge schema, router transitions, or endpoint snapping based on this note. The current access behavior remains unchanged until source-PBF counts, component-boundary semantics, synthetic regressions, and data-backed OD results are reviewed.


## Exact production-router integration points inspected

The schemaVersion 3 runtime from Run #138 was inspected directly (`js/osm-graph.js`, `js/navigation.js`, and `js/router.js`):

1. `NaviOSMGraph.nearestSegments()` returns projected road-segment candidates and retains the original edge object as `candidate.edge`. It ranks candidates by distance and optional heading; it does not currently rank by access-purpose or "entrance to destination area" semantics.
2. `NaviNavigation.routeFromSnaps()` selects a small compatible set of start/goal snap candidates, then builds virtual endpoint edges.
3. Start virtual edges are manually constructed by copying known fields (`way_id`, `highway`, `name`, `speed`, toll/bridge/tunnel/layer). A future `accessComponentId` / no-through field would **not** be copied automatically by this start-edge constructor. The direct-start-to-goal virtual edge is also manually constructed. The goal virtual edge uses object spread from the candidate edge, so it keeps additional fields.
4. `NaviRouter.findPath()` uses state key `node + incomingWay + incomingFrom`. A terminal-access extension would need to add the access component/state to this key and enforce transitions before relaxation, alongside the existing turn-restriction checks.
5. The current endpoint coordinates are projections onto the nearest road segment. For a POI generated from a closed area way, the representative POI point is not guaranteed to be the road entrance. Snapping the area centroid/representative point to the nearest perimeter edge can make a facility ring appear to be its only routable entrance.

Required implementation checklist if this proposal is later approved:
- add a verified access-zone / component lookup to the graph without altering existing V3 route behavior when the lookup is absent;
- propagate component and no-through metadata through every virtual endpoint edge, including both start candidates and same-edge direct routes;
- ensure snap candidate selection does not prefer an illegal area ring over an explicit entrance/access road;
- associate named POI areas with routable entrance nodes or entrance road segments from source-PBF geometry and tags;
- test origin-inside, goal-inside, entry, exit, multiple-zone, turn-restriction and grade-separated crossing cases;
- record added payload size and route-state growth before considering iPhone Safari memory costs.

This integration review is static source inspection only. It does not claim the candidate model is implemented or that POI entrance mapping is complete.
