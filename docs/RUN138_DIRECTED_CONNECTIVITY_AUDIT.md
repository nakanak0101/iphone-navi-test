# Run #138 directed connectivity audit

Status: offline structural measurement only. No production SCC pruning or routing behavior change is included.

## Input identity

- Source Run: `49703370871`
- Package schema: `NAVICSR1` version `1.0` (standalone experimental CSR)
- Nodes: `1,944,978`
- Directed edges: `4,173,284`
- Source routing gzip SHA-256: `3864005fa647c5bbfc422cc19df4c3841938bc20ef12a1e590c66796fe4668a6`
- CSR binary SHA-256: `748476d0c721af27c42b7c62825df6b3f40a8a95fce0e53518a31fc594bc0a82`

The CSR was used only as an analysis input. The PWA still uses schemaVersion 3 JSON.gz as its authoritative routing graph.

## Directed and weak connectivity results

| Metric | Measured value |
|---|---:|
| Directed strongly connected components | 5,403 |
| Largest directed SCC | 1,922,802 nodes |
| Largest directed SCC share | 98.8598329% |
| Nodes outside largest directed SCC | 22,176 |
| Singleton directed SCCs | 4,127 |
| Weakly connected components | 1,202 |
| Largest weak component | 1,927,822 nodes |
| Largest weak component share | 99.1179335% |
| Nodes outside largest weak component | 17,156 |
| Singleton weak components | 0 |
| Outdegree-zero nodes | 252 |
| Indegree-zero nodes | 277 |
| Isolated nodes (both in/out degree zero) | 0 |
| Maximum outdegree / indegree | 11 / 10 |
| Median outdegree / indegree | 2 / 2 |
| P95 outdegree / indegree | 3 / 3 |

Largest directed SCC sizes (top 10): 1,922,802; 883; 564; 448; 329; 316; 301; 299; 201; 189.

## Method

The audit read the `node_edge_offsets` and `edge_target` sections from the exact NAVICSR1 binary. It constructed a sparse directed adjacency matrix with one entry per directed edge, then used SciPy `connected_components` twice:
- `directed=True, connection="strong"` for directed SCCs;
- `directed=True, connection="weak"` for weakly connected components.

The analysis asserted the CSR offsets begin at zero, end at the directed edge count, target indices are within the node table, and each section byte length agrees with its declared element count and type.

## Interpretation and limits

The largest directed SCC contains almost 98.86% of the graph, but 22,176 nodes sit outside it. The weak graph has no singleton components, while the directed graph has 4,127 singleton SCCs. This establishes that those singleton SCC nodes are not isolated in the undirected sense; it does not, by itself, identify the reason for each one-way separation.

These counts are structural diagnostics, not a legal-road determination. They do not prove that an edge is suitable for ordinary passenger cars, and they do not prove that every node outside the largest SCC is unusable. Do not delete or filter those nodes based only on SCC membership.

Before any SCC-based routing restriction is considered:
1. map all 20 agreed OD anchors to the graph and record snap distances;
2. test both directions where the road network is expected to be directional;
3. report OD reachability and route distance before/after any candidate filter;
4. preserve local access to destinations that are validly reachable even if they are outside the largest SCC;
5. compare candidate membership against the original JSON graph and edge tags.

No iPhone Safari, GPS accuracy, or end-to-end navigation validation is implied.
