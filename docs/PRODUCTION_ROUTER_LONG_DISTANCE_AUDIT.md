# Production router long-distance audit

Updated: 2026-12-19 JST

## Source inspected

The exact V1.6.1 app package used by the Run #158 workflow contains js/router.js and js/navigation.js. The current router exposes NaviRouter.findPath(), prepareGraph(), pathStats(), and buildInstructions().

Verified source behavior:

- findPath() is a synchronous A* search over a MinHeap. Its state identity contains node, incoming way, and incoming-from node.
- prepareGraph() calls getHeuristicBounds(). The first call scans the whole directed adjacency graph to calculate a global minimum edge-length/geodesic ratio and maximum effective speed, then stores graph._heuristicBounds.
- navigation.routeFromSnaps() calls prepareGraph(graph) before constructing the lightweight virtual-endpoint overlay. The cached bounds are inherited by that overlay and reused.
- findPath() returns a visited-state count, but the current source has no explicit maxVisited/state budget or AbortSignal handling. Because it is synchronous, a browser user cannot interrupt a long search while the main thread is executing it.

## Synthetic production-source test

The accompanying CI test loads the actual V1.6.1 router.js from iphone_navi_v1_6.zip and:

1. Searches a one-way 15,000-node chain from end to end and verifies every directed edge and the exact distance cost.
2. Verifies the reverse direction remains unreachable.
3. Compares actual production A* costs to an independent Dijkstra oracle on a 14x14 directed grid for shortest and fastest modes, including avoidTolls cases.
4. Records prepareGraph() time, findPath() time, visited-state counts, and the current absence/presence of explicit abort/budget hooks.

The CI timing and visited-state counts are synthetic Linux/Node observations, not iPhone Safari measurements or Chiba routing timings.

## Interpretation and next gate

This validates basic optimality and long-route behavior of the current production router on controlled directed graphs. It does not prove behavior on the full Chiba graph, real road snap endpoints, every turn-restriction combination, or real driving legality.

The missing user-interruptible cancellation and explicit search budget are real architectural limitations for a synchronous main-thread search. Do not add a fake AbortSignal option to a synchronous function: a signal cannot be observed while the event loop is blocked. Any future implementation should choose a genuinely yielding/worker-based design or an explicit synchronous expansion budget with a distinct non-route status, preserve current caller compatibility, and test route-quality before/after.

No production router, graph schema, route cost, turn policy, CSR default, PMTiles or deployment behavior is changed by this PR.

## Validation result: production source CI

Workflow Run 50325956250 completed successfully on Node v24.22.3 / Linux x64.

- Directed chain: 15,000 nodes and 14,999 directed edges.
- Route result: all 14,999 edges traversed; cost 13.66194073645337 km, equal to the independently calculated chain distance.
- Expanded states: 14,999.
- prepareGraph() first-pass time: 28.68 ms.
- findPath() time after preparation: 52.91 ms.
- Reverse direction: correctly unreachable.
- Five 14x14 grid OD cases (shortest, fastest and avoidTolls) matched the independent Dijkstra oracle for route cost. The five cases expanded 574–665 states.

These times/counts describe only the synthetic Linux/Node fixture. They are not Chiba build timing, full graph timing or iPhone Safari timing.

The test also scanned the inspected source and found no explicit AbortSignal support and no explicit visited-state budget. This confirms the documented API limitation for this source revision; it does not mean the router lacks any internal search progress count, because findPath() returns a visited count after completion.
