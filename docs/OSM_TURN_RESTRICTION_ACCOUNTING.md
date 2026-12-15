# OSM turn-restriction accounting contract

Status: specification and audit checklist. This does not claim that the historical Chiba counts have been fully reconciled.

## 1. Why the counters must not be added blindly

A compiler pipeline often reports overlapping dimensions:
- all OSM restriction relations found in the PBF extract;
- relations spatially relevant to the clipped region;
- relations whose via-node/via-way geometry intersects the emitted graph;
- relations supported by the compiler;
- relations rejected as malformed or unsupported;
- relations whose referenced from/to way or via element is outside the graph.

These are not necessarily mutually exclusive. A single relation may be spatially relevant, unsupported because it is conditional, and also have a missing way reference. Adding such counters can double-count.

## 2. Required mutually exclusive primary disposition

Every relation discovered by the source scan must receive exactly one primary disposition:
1. `compiled` — all required members resolved and the restriction encoded in the output graph.
2. `outside_graph` — valid relation, but required members are outside the clipped/emitted graph.
3. `unsupported_semantics` — relation requires a semantic feature not implemented by this compiler, such as via-way, conditional, vehicle-specific, or same-way non-U-turn behavior. The current source scan does not spatially filter relations first, so this bucket is source-PBF-wide and must not be described as Chiba-only.
4. `malformed` — required tags or members are missing/invalid or the relation violates the source schema.
5. `ambiguous` — references exist but cannot be mapped to a unique directed transition using available geometry.
6. `duplicate` — exact semantic duplicate of another relation; retain a reference to the canonical relation.
7. `filtered_by_profile` — relation is outside the configured routing profile by an explicit documented rule. Do not use this for unknown or unsupported semantics.

The total identity must hold:
`found = compiled + outside_graph + unsupported_semantics + malformed + ambiguous + duplicate + filtered_by_profile`.

No relation may remain unclassified. The audit should also report secondary flags, but secondary flags must not be included in the primary sum.

## 3. Secondary dimensions

Each relation should also record:
- restriction value: `no_*`, `only_*`, or unknown;
- via type: `via_node`, `via_way`, multiple via members, or invalid;
- conditional: absent, supported expression, or unsupported expression;
- vehicle applicability: generic, motor_vehicle, motorcar, hgv, bus, bicycle, foot, other, or unknown;
- member resolution: from-way present/missing, to-way present/missing, via element present/missing;
- clipping: wholly inside, intersects boundary, wholly outside;
- relation source ID for diagnostics in build artifacts only.

Avoid exposing OSM relation IDs in user-facing mobile diagnostics.

## 4. Scope of current source counters

The legacy `Collector.relation()` receives every restriction relation in the input PBF. It does not test relation members against the Chiba polygon before incrementing `restrictionRelationsFound`, classifying unsupported semantics, or counting profile exclusions. Therefore:
- `restrictionRelationsFound`, `turnRestrictionsUnsupported`, `turnRestrictionAccounting.primary`, reasons, and dimensions are **source-PBF-wide** counters.
- `turnRestrictionsCompiled` is the number of compiled restrictions retained in the regional graph.
- `turnRestrictionsOutsideGraph` is the number of otherwise compiled candidates whose via-node is absent from the regional graph. This may include relations outside the target region; it is not a pure Chiba intersection count.

New output must declare this with `turnRestrictionAccounting.scope = source_pbf_all_restriction_relations`, `sourcePbfRestrictionRelationsSeen`, and explicit scope labels for the legacy unsupported/outside-graph counters. The mobile UI should label the unsupported count as source-PBF-wide. Do not interpret it as the number of unsupported restrictions located inside Chiba.

This is intentionally a scope clarification, not a spatial classifier. A future exact regional count needs robust via-node/via-way spatial resolution and should be implemented as an additional dimension before any regional unsupported count is published.

## 5. Reconciliation of the historical Chiba report

The previously observed report contained:
- `restrictionRelationsFound = 6,939`
- `turnRestrictionsCompiled = 609`
- `turnRestrictionsUnsupported = 1,788`
- `turnRestrictionsOutsideGraph = 4,523`

The three outcome counters total 6,920, leaving 19 not accounted for under the simplistic assumption that the counters are disjoint and exhaustive. That is a discrepancy to investigate, not proof that exactly 19 relations were dropped. The counters may overlap or use different filters/stages.

The exact legacy source path was then traced: `Collector.relation()` increments the found counter for every restriction; a successful rule enters the candidate list; every unsuccessful reason increments `turnRestrictionsUnsupported` except the single reason `except_motorcar`. The candidate list is later partitioned into `turnRestrictionsCompiled` and `turnRestrictionsOutsideGraph`. Therefore, under that source logic, the residual 19 is implied to be the number of `except_motorcar` relations—not an arbitrary unknown bucket. The historical artifact did not emit that reason count directly, so the exact number still needs confirmation from the same-PBF rebuild using the new `filtered_by_profile` counter.

## 6. Required tests

- A fixture for every primary disposition.
- Exactly-one-primary-disposition assertion per relation.
- Sum-to-found invariant.
- Secondary flags may overlap without changing the primary sum.
- Duplicate canonicalization remains deterministic.
- Boundary-crossing way/via members resolve consistently.
- Unsupported conditional and via-way relations remain visible as unsupported; they must not silently become unrestricted.
- Missing from/to/via references are separately explained.
- Deterministic output across repeated builds from the same PBF and configuration.

## 7. Acceptance

Do not claim the 6,939 historical relations reconcile until the same-source rebuild emits the mutually exclusive breakdown and the primary total matches exactly. Keep the routing policy conservative: an unresolved restriction must not be converted into an unrestricted movement. This is a reporting and audit specification; it does not change routing behavior.


## 8. Instrumentation patch status

An isolated patcher, `tools/apply_restriction_accounting_patch.py`, now adds the mutually exclusive primary disposition counters and overlapping secondary dimensions to the extracted builder. The classification helper separates:
- `except_motorcar` into `filtered_by_profile`;
- same-way non-U-turn geometry into `ambiguous`;
- via-way and conditional/unknown restriction semantics into `unsupported_semantics`;
- missing or invalid members into `malformed`;
- valid compiled candidates outside the final graph into `outside_graph`.

The builder asserts that the primary disposition sum equals the total relation count before writing the package. The existing `turnRestrictionsUnsupported` field is retained for compatibility as the broad count of non-profile-filtered relations that did not compile; the new nested `turnRestrictionAccounting.primary` object is the authoritative mutually exclusive breakdown.

The current patcher emits five secondary dimensions: restriction kind, via type, conditional presence, vehicle applicability, and a coarse OSM member-resolution class. It does not yet emit geometric clipping status or graph membership of each from/to way. The `duplicate` bucket is reserved but no duplicate canonicalization is performed yet, so it remains zero. The primary sum is still exhaustive because every discovered relation receives exactly one of the current primary dispositions.

Synthetic fixtures now test the implemented classification rules and exact sum invariant against the real V1.6.1 builder source. The exact Chiba PBF has not yet been rebuilt with this instrumentation, so the historical residual 19 remains unresolved. In particular, do not claim those 19 are `except_motorcar` until the rebuilt same-source report proves it.


## 9. Scope clarification implementation

The current instrumentation now records the source-PBF scope explicitly in both package metadata and build report. The legacy fields remain intact for schemaVersion 3 compatibility. The app status text distinguishes regional compiled restrictions from the source-PBF-wide unsupported count and labels outside-graph counts as compiled candidates not retained in the regional graph. This does not claim a Chiba-only count of unsupported relations.
