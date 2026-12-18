# Vehicle-road classification source audit

Status: source audit complete; no allowlist implementation or road-edge filtering has been applied.

## Exact source artifact

The source files below were extracted by GitHub Actions from the `iphone_navi_v1_6.zip` archive (`VERSION.txt = 1.6.1`) after the workflow applied its vehicle-barrier and turn-restriction-accounting patch steps.

- Workflow Run: `49777912687` (Run #141)
- Audit artifact ID: `16988861268`
- Audit artifact ZIP size: `11,380` bytes
- Audit artifact ZIP SHA-256: `46594046e49f2d644891f7a48f40c91901bdc94ceaedb07babf041209a344ac5`

SHA-256 values recorded inside `SHA256SUMS.txt`:

| File | SHA-256 |
|---|---|
| `tools/routing_rules.py` | `57734b58c76d7df298655c2333be269c294efcc7a1af4bf06e0db5de7ccfead4` |
| `tools/build_region.py` | `72a051520901e6eb640f76d1b87c246bf2a31a1a25df18e405bb631a419b9924` |
| `tests/routing_rules_test.py` | `842ad27ec93837b638183485ce214cdeb85ef3e7c7cfa70fdcc9f27eb87f58d1` |

The artifact is separate from the iPhone runtime package. Its checksums can be verified with `sha256sum -c SHA256SUMS.txt` from the extracted artifact root.

## Confirmed current behavior

### 1. Highway filtering is an exclusion list, not an allowlist

In `routing_rules.py`:

```python
EXCLUDED = {
    "footway", "path", "cycleway", "bridleway", "steps",
    "pedestrian", "construction", "proposed"
}
```

Both `Collector.way()` in `build_region.py` and `compile_way_segments()` reject a way when its `highway` tag is absent or appears in `EXCLUDED`. There is no positive allowlist check in either path.

Consequently, any other non-empty `highway` value may pass this class gate if its access and one-way tags pass. Examples that require an explicit decision and regression fixture include `track`, `busway`, `raceway`, `platform`, `corridor`, `elevator`, `rest_area`, and `services`. This is a code-path finding; this audit does not claim that every example occurs in the Run #138 regional graph.

### 2. Unrecognized highway values receive a default speed

The `SPEED` table contains 15 named classes (motorway through road, including their listed link classes, residential, living_street and service). `speed_kmh()` falls back to 25 km/h when a class is not in this map. The existence of the `SPEED` table therefore does not currently act as a filter.

### 3. Access allow-values are broader than unrestricted passenger-car access

The `ALLOWED` set includes `yes`, `permissive`, `designated`, `destination`, `delivery`, and `customers`. `access_allowed()` accepts the first explicitly present access key in this order: `motorcar`, `motor_vehicle`, `vehicle`, `access`. Conditional access keys are rejected. The implementation has no destination/customer qualification evaluator, so the meaning of destination-, delivery-, and customer-restricted access needs an explicit profile policy review before treating every such way as generally routable.

The module also declares `DENIED`, but `access_allowed()` does not use that set; it performs membership checks against `ALLOWED`.

### 4. Per-road-class accounting is missing

The Collector records unsupported access-way and unsupported one-way totals, but does not emit a per-`highway` count of source ways, kept ways, or directed edges. The current build report therefore cannot quantify the before/after impact of a future class allowlist.

### 5. Existing tests do not cover the full classification boundary

The archived `routing_rules_test.py` covers representative `residential` edges and access/oneway behavior. It does not provide a complete positive/negative matrix for the highway classes above, nor does it verify that unknown highway values are rejected.

## Safe implementation sequence

1. Add per-class counters first, without changing filtering. Record source candidate ways, rejected ways by reason, clipped directed edges, and final kept directed edges.
2. Define a reviewed passenger-car allowlist and separate policy for `service` subtypes and `track`. Do not infer this policy from the speed table alone.
3. Decide how `destination`, `delivery`, and `customers` access is handled for the default passenger-car profile.
4. Add table-driven tests for every allowed class, every rejected class, unknown classes, missing `highway`, access precedence, one-way direction and barrier nodes.
5. Run the same data input before/after and report road-class edge deltas, node deltas, graph size, CSR bytes, and all 20 OD-anchor reachability/snap/distance outcomes.
6. Keep schemaVersion 3 JSON.gz backward compatibility unchanged. Keep CSR default-off and treat it only as a separate validation output.

No road-class filter has been changed in this audit. No before/after edge-count or iPhone-device result is claimed.


## Synthetic characterization against the audited source

The exact audited `routing_rules.py` was imported locally and exercised with a single synthetic two-node segment for each class below. For each one-segment fixture, `compile_way_segments()` emitted two directed edges (the default bidirectional case), `access_allowed()` returned true, and `speed_kmh()` returned the unmapped-class fallback of 25 km/h:

| Synthetic `highway` value | Excluded today? | Directed edges emitted | Speed used |
|---|---:|---:|---:|
| `track` | no | 2 | 25 km/h |
| `busway` | no | 2 | 25 km/h |
| `raceway` | no | 2 | 25 km/h |
| `platform` | no | 2 | 25 km/h |
| `corridor` | no | 2 | 25 km/h |
| `elevator` | no | 2 | 25 km/h |
| `rest_area` | no | 2 | 25 km/h |
| `services` | no | 2 | 25 km/h |
| `unknown_future_class` | no | 2 | 25 km/h |

A separate fixture confirmed `access=yes`, `permissive`, `designated`, `destination`, `delivery`, and `customers` are all accepted by the current helper; `private` and `no` are rejected.

These are small synthetic code-path tests, **not** counts or evidence that those tags occur in the Run #138 Chiba graph. They demonstrate why a positive allowlist and explicit access profile policy are needed before treating every emitted edge as an ordinary passenger-car road.


## Access-purpose semantics: accepted does not mean unrestricted through traffic

The helper accepts all six values in `ALLOWED`, but these values do not all mean the same thing for ordinary passenger-car navigation:

| Value | OSM meaning | Safe general through-routing interpretation |
|---|---|---|
| `yes` | Public access is legally allowed | Generally routable, subject to mode-specific overrides |
| `permissive` | Public may use it with the owner's permission | Generally routable |
| `designated` | Designated for the specific mode when used on that mode-specific key | Review the selected key/mode |
| `destination` | Local/destination traffic only; through traffic is forbidden | Not an unrestricted through edge; route-purpose/terminal handling is required |
| `delivery` | Only when making a delivery | Not generally available to ordinary trips |
| `customers` | Only customers/visitors of the associated facility | Not generally available to unrelated trips |

The exact current code path is:
1. Reject any way with conditional access in `access:conditional`, `vehicle:conditional`, `motor_vehicle:conditional`, or `motorcar:conditional`.
2. Select the first populated key in specificity order: `motorcar` → `motor_vehicle` → `vehicle` → `access`.
3. Return `value in ALLOWED`. For `destination`, `delivery`, and `customers`, this returns `True` without checking the origin, endpoint, trip purpose, or whether the route merely passes through the restricted segment.
4. The emitted schemaVersion 3 edge record does not retain the access value or a no-through-traffic flag, so the runtime router cannot recover the distinction later.

OSM's access guidance defines `destination` as access only when travelling to the element/area, and identifies `delivery` and `customers` as purpose/group-restricted values. It also notes that a service road with `access=customers` is only for customers. Valhalla's public routing-tag documentation demonstrates one compatible treatment: it marks `destination`, `delivery`, and `customers` as `no_thru_traffic`, so a route may start or end on such a way but cannot use it as a general through shortcut.

### Why simply changing ALLOWED is not yet the final fix

A blanket rejection of `destination`, `delivery`, and `customers` would be conservative for through traffic but can remove legitimate access to houses, businesses, loading areas, and customer destinations. A better policy needs to separate:
- **General through access**: `yes` / `permissive` and explicitly allowed mode-specific access.
- **Terminal/local access**: `destination` and possibly `customers`, only when the final route endpoint qualifies for the restriction.
- **Purpose-specific access**: `delivery`, only when the trip mode/purpose is explicitly selected; the default general-car profile should not assume delivery.
- **Restricted**: `no` / `private` and more specific mode overrides.

This requires route-state semantics or an explicit conservative fallback. A boolean `access_allowed()` alone cannot represent the distinction. A future schema revision or a build-time filtered graph may need to carry access-purpose classes so the router can reject leaving a restricted subgraph back onto public roads while still allowing a valid destination trip.

### Required follow-up measurements and tests

- Count source-PBF access values by specificity key (`motorcar`, `motor_vehicle`, `vehicle`, `access`) and by highway class. The new Run #149 diagnostics count these dimensions separately and do not treat them as mutually exclusive totals.
- Add synthetic routes with a restricted subgraph between two public roads. Verify that `destination` / `customers` can be used only when the requested destination is within that subgraph, and that `delivery` is not available in the default non-delivery profile.
- Test mode-specific precedence, e.g. `access=no + motorcar=yes` and `access=yes + motorcar=no`, with the exact selected key and route result recorded.
- Compare multiple OD fixtures, including both local destinations and through routes, before any behavior change.
- Keep schemaVersion 3 compatibility and the default route engine unchanged until the new policy has a verified migration and regression plan.

No access policy or runtime edge record has been changed by this audit.


### Exact access-precedence characterization (Run #149 source artifact)

The following cases were executed directly against the exact archived `routing_rules.py` from Run #149, not reimplemented from memory:

| Synthetic tags | `access_allowed()` | Interpretation |
|---|---:|---|
| `access=no + motorcar=yes` | true | Specific motorcar permission overrides generic denial |
| `access=yes + motorcar=no` | false | Specific motorcar denial overrides generic permission |
| `access=destination + motor_vehicle=yes` | true | Specific motor_vehicle permission overrides generic destination restriction |
| `access=yes + motorcar=destination` | true | Specific destination-only value is accepted as ordinary routing |
| `access=customers + vehicle=yes` | true | Specific vehicle permission overrides generic customer restriction |
| `access=delivery + motorcar=yes` | true | Specific motorcar permission overrides generic delivery restriction |
| `access=private + motor_vehicle=permissive` | true | Specific motor_vehicle permission overrides generic private restriction |
| `access=no + motorcar=""` | false | Empty specific value is skipped; generic denial applies |
| `access=destination + access:conditional=""` | false | Mere presence of the conditional key causes rejection, even when its value is empty |

This confirms that the specificity precedence is implemented as intended for conflicting general and mode-specific access values. It also confirms the separate gap: when the *effective* most-specific value itself is `destination`, `customers`, or `delivery`, the current function still returns true without a no-through or trip-purpose distinction.

### `designated` value needs key-context review

The current `ALLOWED` set accepts `designated` for every key, including generic `access=designated`. In the exact same source, `barrier_blocks_motor_vehicle()` deliberately allows `designated` only on mode-specific keys and excludes generic `access=designated` as ambiguous. That internal policy difference should be resolved explicitly. Do not assume that a generic `access=designated` means ordinary passenger cars are permitted.

No access implementation or runtime behavior has been changed by these synthetic characterizations.


## Scope boundary of the Run #149 additive counters

The current diagnostic patch deliberately emits several scopes separately. They must not be read as one interchangeable table:

| Report field | Scope | Grouping |
|---|---|---|
| `sourcePbfHighwayWaysSeen` | Entire source PBF (Kanto extract) | By `highway` value |
| `sourcePbfDispositionCounts` | Entire source PBF | By `highway` and mutually exclusive disposition |
| `regionalAndGraph.outsideRegionalBBox` | Entire source PBF ways classified outside the Chiba buffered bounding box | By `highway` |
| `regionalAndGraph.retainedInRegionalBBox` | Ways retained for the Chiba build after the bbox test | By `highway` |
| `regionalAndGraph.compiledDirectedEdges` | Directed edges emitted into the Chiba graph | By `highway` |
| `sourcePbfTagDimensions` | Entire source PBF, highway-tagged ways only | By tag key/value, **not cross-tabulated by highway** |
| `serviceSubtype` / `tracktype` | Entire source PBF, plus their specialized retained/edge counters | Specifically for `service` / `track` |
| `sourcePbfGeometryDimensions` | Entire source PBF, highway-tagged ways only | By `highway`, closed-way and `area=*` dimensions; **not limited to the Chiba region** |

The source-PBF disposition counters reconcile independently for each `highway` class. The regional edge counters reconcile to the regional package's edge total. But the current general access/surface/smoothness tag-dimension report cannot answer questions such as "how many Chiba `track` ways are `surface=gravel` and `motorcar=destination`?" The separate aggregate counts must not be combined to infer that cross-tabulation.

Likewise, the source-PBF closed-way / `area=*` table can show that a class has closed `area=yes` ways somewhere in Kanto, but cannot by itself say how many such ways were retained in the Chiba graph.

### Recommended next measurement-only extension

After Run #149 completes, a later no-filter diagnostic patch should add:
- `sourcePbfTagDimensionsByHighway[highway][tag][value]` for PBF-wide cross-tabs;
- `regionalTagDimensionsByHighway[highway][tag][value]` for ways that passed the Chiba bbox-retention gate;
- `regionalGeometryDimensionsByHighway[highway]` for closed-way / `area=*` counts among Chiba-retained ways;
- a reconciliation check that every retained regional way contributes exactly once to its per-highway regional tag and geometry counts.

These are overlapping dimensions and must remain separate from the mutually exclusive primary disposition totals. The extension should not change route filtering, output edge schema, speeds, or the PWA router. The exact new-source PBF build should be completed first so the current Run #149 artifact remains available as a before-extension comparison.

No production filter or route behavior is changed by this scope clarification.


## Distinguish per-tag marginals from joint tag combinations

The PR #16 regional diagnostics add `highway × tag-key × tag-value` tables. For a given `highway`, they report each tag key independently. For example, they can report:
- number of regional `track` ways with `surface=gravel`;
- number of regional `track` ways with `tracktype=grade4`;
- number of regional `track` ways with `motorcar=destination`.

Those are **marginal counts**, not an intersection. They cannot by themselves prove how many of the same way records have both `surface=gravel` and `motorcar=destination`, or how many `grade4` ways have `access=no`.

A second-stage diagnostic may be justified after the regional marginals are available. Keep it narrowly targeted to classes whose policy is genuinely under consideration:
- `tracktype × surface × effective access key/value` for `highway=track`;
- `service subtype × surface × effective access key/value` for `highway=service`;
- `area=yes × closed-way × highway` for `services` and `rest_area`.

The "effective access" dimension must reflect the exact specificity order (`motorcar` → `motor_vehicle` → `vehicle` → `access`) and record conditional-access rejection separately. Raw key/value marginals must not be combined as if their intersections were known.

Do not create an unbounded Cartesian product of every OSM tag. Record only the selected keys, explicitly bucket missing values, and verify each joint combination sum equals the corresponding regional way total for that highway. This remains measurement-only; no filter, speed, or runtime behavior changes.
