# JSON / CSR turn-restriction semantic parity audit

Status: discrepancy confirmed by source inspection and a small executable fixture. Correct semantics for overlapping `only_*` relations is not declared resolved here. Do not enable CSR routing based on this audit.

## Exact implementations compared

| Implementation | Rule for multiple matching `only` rows from the same incoming way / via node |
|---|---|
| Run #138 runtime `js/router.js` (`NaviRouter.transitionAllowed`) | OR: `onlyRules.some(Boolean)`; an outgoing way is admitted when it matches any applicable only target |
| Experimental `experiments/csr-graph.js` (`transitionAllowed`) | AND: `allowedOnly = allowedOnly && match`; an outgoing way must match every applicable only target |
| `tests/test_v163_routing_contracts.py` specification helper | AND: `intersect_only_exits()` explicitly intersects allowed-exit sets |

This is an implementation mismatch, not merely a naming difference.

## Synthetic parity fixture

At via node `V`, the incoming edge is from way `10`. Two simultaneous relations are present:
- only way `20`;
- only way `30`.

The audited JSON runtime returns a route to either target. The audited CSR rule rejects both targets because neither outgoing way matches both to-ways. The spec helper also returns an empty intersection for the two single-element allowed sets.

The local fixture ran against the exact packaged `js/router.js` and reproduced the JSON runtime's OR behavior. The CSR AND behavior was checked against the exact `experiments/csr-graph.js` source. The test uses synthetic relations; it does not assert that this relation combination occurs in the Chiba dataset.

## Why this audit does not choose OR or AND

The OSM turn-restriction guidance says that several separate restriction relations may exist at a junction, and describes the ordinary from/via/to relation form. It does not explicitly settle how two contradictory `only_*` relations with the same from-way and via-node but different to-ways must be combined by a router. See:
- [OSM Wiki: Turn restrictions](https://wiki.openstreetmap.org/wiki/Turn_restrictions)
- [OSM Wiki: Restriction type](https://wiki.openstreetmap.org/wiki/Restriction_type)

Treating the rule as OR can allow an exit that another simultaneous `only_*` relation disallows. Treating it as AND can leave no valid exit when the relations conflict. The correct behavior must be determined from the applicable OSM semantics and validated against real relation patterns / reference routing behavior, not chosen to make either implementation pass.

## Required parity work before CSR routing can be enabled

1. Inspect all Run #138 (and next fresh PBF) combinations sharing the same `fromWay` + `viaNode` and multiple `only` targets. Report counts and relation IDs in a diagnostic that does not expose personal information.
2. Determine whether the combinations are valid concurrent restrictions, contradictory data, or cases requiring a richer model such as lane/direction context.
3. Choose and document one canonical rule with explicit treatment for contradictory sets.
4. Add the same table-driven fixture to JSON runtime and CSR tests. Include one only row, two different only targets, duplicate targets, same-way U-turn, and mixed no/only rows.
5. Keep schemaVersion 3 JSON.gz authoritative and CSR default-off until both implementations produce identical decisions for all accepted fixtures and the real relation sample.

No production router or CSR implementation was changed as part of this audit.


## Run #138 compiled-data check

The same Run #138 CSR binary was grouped by `viaNode` + `fromWay` index. This is the regional compiled subset only (597 rows at 375 via-node indices), not all 6,940 source-PBF restriction relations.

- Total (via-node, from-way) groups: 528
- Groups with at least one `only` row: 134
- `only` rows: 134
- Groups with multiple `only` rows: 0
- Groups containing both `no` and `only` rows: 1

Thus, the OR/AND difference for multiple distinct `only` targets does **not** alter any grouped decision in the current Run #138 compiled regional subset: every group with an `only` row has exactly one such row. The one mixed `no` + `only` group still has a single `only` row, and both implementations check matching `no` rules first.

This does not close the semantic issue: it may appear in later source data, and the compiled regional subset excludes unsupported, outside-graph and profile-filtered source relations. Keep the parity gate before any CSR runtime enablement.
