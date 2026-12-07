# CSR Typed-State A* Experiment Report

Status: experimental only. This code is isolated on `experiment/csr-admissible-astar`; it is not integrated into the iPhone NAVI application and must not replace the production router.

## Heuristic construction

The experiment uses the same graph-wide lower-bound idea as the current production router:
- Shortest-distance mode: `h(u) = max(0, dE7(u, goal) - ε) × min_e(length(e) / (dE7(e.from,e.to) + ε))`.
- Fastest-time mode: `h(u) = max(0, dE7(u, goal) - ε) / max_e((dE7(e.from,e.to) + ε) × speed(e) / length(e)) × 60`.

Here `ε = 0.00002 km` (2 cm) bounds the pairwise geodesic error caused by rounding both endpoint coordinates to E7. Edge ratios use an upper bound on geodesic length; the goal-distance term uses a lower bound. The result is rounded down into a Float32 per-node cache with another 1e-6 relative margin. CI checks the consistency inequality `h(u) ≤ c(u,v) + h(v)` for every directed edge.

This is a conservative heuristic for the currently represented cost model and spherical geodesic calculation. A production version must re-derive and test the bound for every cost component, speed profile, edge length precision, coordinate encoding and restriction-state model. It must also fail safely if a graph contains missing or invalid geometry.

## Results from host-side CI

| Network | Nodes | Directed edges | Route checks | Dijkstra states | A* states | A* reduction | Dijkstra median | A* median |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Uniform 45×45 grid, before per-node heuristic cache | 2,025 | 7,920 | 22 | 7,915 | 7,389 | 6.65% | 0.632 ms | 1.464 ms |
| Uniform 45×45 grid, with cache + E7 uncertainty | 2,025 | 7,920 | 22 | 7,915 | 7,431 | 6.11% | 0.653 ms | 1.362 ms |
| Varied 180×180 grid with directed long-distance express links, fastest | 32,400 | 129,240 | 1 query × 5 samples | 124,042 | 64,105 | 48.32% | 15.49 ms | 10.66 ms |
| Same varied network, avoid tolls | 32,400 | 129,240 | 1 query × 5 samples | 126,176 | 70,601 | 44.05% | 16.11 ms | 11.79 ms |

All comparisons returned identical optimal route costs within the test tolerance. Random differential testing also covered 960 queries across 20 deterministic directed graphs with fastest/shortest and avoid-tolls on/off. A* and Dijkstra agreed on reachability and route cost. Same-way no/only U-turn fixtures, multiple only-turn relations and fractional maxspeed are tested separately.

The per-node heuristic cache adds 4 bytes per graph node: 8,100 bytes on the 45×45 grid and 129,600 bytes on the 32,400-node network. The total typed-state A* workspace on the large network was 1,729,644 bytes, versus 1,600,044 bytes for Dijkstra. The cache avoids repeated geodesic calculations for multiple arrival-edge states at one node.

## Interpretation

The small grid still favors typed-state Dijkstra in wall-clock time even though A* expands fewer states. On the larger varied network, cached A* reduced median time by roughly 31% (tolls allowed) and 27% (tolls avoided) in this CI run. This suggests the choice may depend on route scale and network structure; it does not establish a universal winner.

These are single-host synthetic benchmarks on an Ubuntu GitHub runner. They are not iPhone Safari measurements, not representative Chiba route tests, and not sufficient to select a production default. The realistic Chiba CSR builder, road-name/spatial chunk integration, full turn/access/vehicle semantics, memory-pressure tests and actual iPhone benchmarks remain open.

## Next gates

1. Pass the tiny-edge E7 quantization regression and all existing experiment tests.
2. Differential-test a real Chiba CSR graph against the production JSON router over deterministic and random routes.
3. Include via-way, conditional, barrier, one-way, access, vehicle dimension/weight and no-route semantics before comparing runtime candidates.
4. Measure end-to-end A* and Dijkstra peak memory, route latency, heuristic-bound build time and cache memory on representative Chiba routes.
5. Test on actual iPhone Safari in airplane mode, including force-quit/relaunch and rerouting.

No change to the production app is authorized by this report. The existing JSON router remains authoritative.

## E7-safe cached heuristic follow-up

The first cached heuristic implementation failed an edge-consistency test on a 45×45 grid. The cause was the mismatch between edge lengths compiled from original source coordinates and node coordinates rounded to E7. A very short edge can have its measured geodesic distance shifted enough by coordinate quantization that the computed heuristic slightly overestimates.

The implementation was corrected with an explicit 0.00002 km (2 cm) pairwise geodesic uncertainty allowance:
- Edge-wide lower-bound coefficients use an upper bound on the edge geodesic distance (measured E7 distance + 2 cm).
- Node-to-goal heuristic distances use a lower bound (max(0, measured E7 distance − 2 cm)).
- The per-node Float32 heuristic cache is rounded down with another 1e-6 relative margin.
- The cache adds 4 bytes per node to A* workspace. The large 32,400-node benchmark therefore adds 129,600 bytes (from 1,600,044 to 1,729,644 bytes).

The corrected experiment run (47722298858) passed the grid and large varied-network tests; run 47722411331 passed again after adding a tiny-edge E7 quantization fixture. Latest cached results from Run 47722411331:

| Network | Nodes / edges | Dijkstra median | A* median | A* expanded-state reduction | Extra A* cache |
|---|---:|---:|---:|---:|---:|
| 45×45 uniform grid | 2,025 / 7,920 | 0.881 ms | 1.386 ms | 6.11% | 8,100 B |
| 180×180 varied network, fastest | 32,400 / 129,240 | 15.46 ms | 10.81 ms | 48.32% | 129,600 B |
| 180×180 varied network, avoid tolls | 32,400 / 129,240 | 16.24 ms | 11.98 ms | 44.05% | 129,600 B |

The A* and Dijkstra optimal costs matched within the regression tolerance, and the corrected Float32-cached heuristic passed edge-wise consistency checks. The grid still favors Dijkstra; the larger varied network favors A*. This supports a possible scale-dependent strategy but is not a production selection. All results remain synthetic host-CI measurements, not iPhone Safari measurements or Chiba CSR route tests.


## Cold-start heuristic preparation cost and workspace accounting

The large-network benchmark now measures the first graph-wide heuristic-bound scan separately instead of silently warming it before the query timings. On the 32,400-node / 129,240-edge varied network, this one-time preparation took 9.19 ms on the CI host. This scan is O(E) and must be included in end-to-end cold-route timing unless the bounds are computed during the server build and serialized into the CSR header/manifest.

The Float32 per-node heuristic cache is allocated per A* query and adds 4×N bytes. At the verified Chiba node count (N=1,941,701), the cache alone is 7,766,804 bytes (~7.41 MiB). The Chiba estimate is arithmetic, not a runtime measurement. The cache is not shared between concurrent/overlapping A* requests in this prototype; such a design would either need a bounded query context or serialized access.

Latest cached A* medians from Run 47722597159 on the 32,400-node / 129,240-edge varied network:
- fastest, tolls allowed: typed Dijkstra 17.31 ms vs A* 12.46 ms; expanded states 124,042 vs 64,106 (48.32% fewer).
- fastest, tolls avoided: typed Dijkstra 18.29 ms vs A* 13.83 ms; expanded states 126,176 vs 70,601 (44.05% fewer).
- A* typed workspace 1,729,644 bytes vs typed Dijkstra 1,600,044 bytes; the 129,600-byte difference is exactly 4×32,400 nodes.
- one-time heuristic-bound scan: 9.19 ms, measured separately.

The 45×45 grid still favors Dijkstra in query time (A* 1.386 ms vs typed Dijkstra 0.881 ms) despite 6.11% fewer expanded states. The larger varied graph favors A* on warm queries. No universal default should be selected from these synthetic host tests.
