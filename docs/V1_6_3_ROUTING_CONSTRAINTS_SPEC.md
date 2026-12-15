# iPhone NAVI V1.6.3 Routing Constraints — Implementation-Ready Specification

Updated: 2026-12-06 JST
Review state: design only; advanced feature implementation not started.
Branch: integrate/v1.6.2-source-20261205
PR #2 remains Draft and unmerged.

## 1. Source baseline and provenance

The proven Chiba package workflow uses the official V1.6.1 `iphone_navi_v1_6.zip` plus deterministic patchers. Keep it as the build baseline until one coherent consolidated source tree passes full CI and Chiba data validation.

Two integrated V1.6.2 candidate archives were inspected:
- `iPhone-NAVI-V1.6.2-Integrated-Source.zip` SHA256 `57e05d48800006fcbe0deb2fc94324feee4335cc6295e4ccf5676641b13100c4`
- `iphone_navi_v1_6_2_integrated.zip` SHA256 `00a6558c3768defb99bb5213b282476499c22753aecd1af8bba5a6c5468805b6`

Their main router/compiler/graph/test sources were byte-identical in the inspected copies. Those candidates' own build notes distinguish synthetic tests from real Chiba PBF/package and physical iPhone Safari checks. The archives are candidates, not a production-validated replacement.

## 2. Inspected integrated runtime/compiler

- `js/router.js`: `NaviRouter.findPath`, `transitionAllowed`, `pathStats`, `buildInstructions`, `prepareGraph`.
- Current A* state identity is effectively (node, incomingWay, incomingFromNode), sufficient for tested via-node rules but not ordered via-way sequences.
- `js/osm-graph.js` builds directed adjacency, retains edge attributes, normalizes `way_id` and loads turnRestrictions.
- `tools/routing_rules.py` compiles directed way segments and currently handles a simple single-from-way / single-via-node / single-to-way turn relation. via-way, multiple-via-node and conditional relations remain unsupported.
- `tools/build_region.py` collects relation members and accounts compiled/unsupported/outside-graph rules.
- `js/navigation.js` adds virtual edges for GPS/destination snapping and preserves `restrictionFrom` / `restrictionTo`; any router change must retain this identity.
- `js/app.js` surfaces restriction counts.

## 3. Locally simulated/tested candidate baseline

The following local integrated-candidate software tests were reported PASS:
- `node tests/router.test.js`
- `node tests/turn-restriction-optimality.test.js` (500 randomized shortest/fastest queries vs independent Dijkstra, with U-turn/only-turn cases)
- `node tests/astar-optimality.test.js` (600 randomized directed graph queries vs Dijkstra)
- `node tests/osm-graph.test.js`
- `python -m unittest discover -s tests -p routing_rules_test.py -v` (6 tests)

This does not verify the actual Chiba PBF, complete restriction coverage, browser offline lifecycle or iPhone Safari. The current PR HEAD had no newer workflow run associated with it when checked on 2026-12-06.

## 4. Vehicle profile contract

Runtime/JSON canonical SI fields:
- `height_m` metres
- `width_m` metres
- `length_m` metres
- `gross_weight_t` metric tonnes
- `axle_load_t` tonnes per axle
- `vehicle_class` initially `motorcar`

Supplied fields must be finite positive numbers. Reject zero, negative, NaN, Infinity and malformed values; do not silently clamp. Profile is user configuration persisted separately from regional map payload so changes do not require redownloading data.

Compiler captures:
- `maxheight`, `maxheight:physical`, `maxheight:unsigned`
- `maxwidth`, `maxwidth:physical`, `maxwidth:unsigned`
- `maxlength`, `maxlength:physical`, `maxlength:unsigned`
- `maxweight`, `maxweight:physical`, `maxweight:unsigned`
- `maxaxleload`, `maxaxleload:physical`, `maxaxleload:unsigned`

Do not interpret other vehicle classes until semantics are separately specified. Parser formats are explicit, not magnitude-guessed. Plain numeric values use the documented default unit for that tag. Supported suffixes initially: metres accept `m` and `ft`; weights accept `t` and `kg`. Decimal point is `.`; comma decimal, thousands separators, mixed units, locale-specific values and unsupported suffixes are unparseable until individually specified. No implicit unit guess from numeric magnitude.

Symbolic values (`default`, `none`, `unsigned`, `below_default`, `variable`, `agricultural`, `destination`) are not numeric values and must not be treated as unrestricted by guesswork. Preserve original raw tag and parser reason. Tagged parse result:
`{status:"known_limit"|"no_limit_tag"|"conditional"|"unparseable", value, unit, raw, sourceKey, reason}`.

Dimension result:
- `pass`: known limit and profile dimension <= limit + explicitly defined tolerance.
- `block`: known limit and profile exceeds the limit.
- `unknown`: conditional/unparseable restriction or missing profile dimension for a known numeric limit.
- `not_applicable`: no restriction tag.
Aggregate edge result is `block` if any dimension blocks; else `unknown` if any applicable dimension is unknown; else `pass/not_applicable`.
Default policy: do not silently treat unknown as clear. Return a distinct `constraints_unknown`/needs-confirmation route status or conservatively block in guidance mode. User override must be explicit, warning-gated, and must not change source data. Decide this UX before wiring UI; never collapse unknown into pass.

Tests: below/above/exact boundary; missing profile; all suffixes; malformed/symbolic values; multi-dimension; conditional; missing tag; unit conversion; mode precedence.

## 5. Turn restriction model

Preserve relation string ID, restriction kind/value, all from/to/via members (types/refs/roles), mode/except applicability, raw conditional expression, compile status and reason. Never assume one from, one via and one to member without validating.

### via-node
- Resolve directed incoming edge on from-way ending at via node and outgoing to-way edge starting there.
- Respect oneway, access, carriageway direction and virtual snapped endpoint identity.
- `no_*` rejects only the matched transition.
- `only_*` applies an allowed exit set to the matching incoming approach; do not delete a whole way.
- Ambiguous/missing edge mapping is `ambiguous` or `unsupported`, never guessed.
- Test reversed ways, bidirectional ways, parallel carriageways, loops, same-way restrictions, multiple overlapping only/no rules and snap edges.

### via-way: relation-local automata, not global path suffixes
A generic rolling history suffix is insufficient: the same way-ID sequence can occur in unrelated parts of the graph and spuriously trigger a restriction. Instead:
- Compile each OSM relation into its own directed matcher with explicit `from` start condition, ordered `via` member sequence, `to` completion condition, mode and direction.
- Each active route-search label carries a canonical set/map of active relation-local states, keyed by relation ID and matcher state.
- A relation state starts only when the exact directed from-way / approach condition is matched.
- It advances only along the expected directed segments of that relation's ordered via members.
- If a path deviates from the expected next segment before completion, that relation state is discarded. It must not remain active merely because a later unrelated edge repeats a way ID.
- When the matcher reaches the via-to boundary, apply no/only completion semantics and clear or transition that relation state according to the matcher definition.
- If the path arrives at the same graph node with different active relation states, those are distinct A* states.
- State key, open/closed set, g-score, parent links and reconstruction all include canonical active relation states.
- Multiple relations can be active at once. Do not overwrite one relation state with another.
- For overlapping no_* rules, any completed prohibited sequence rejects.
- For simultaneously active only_* rules on the same directed approach, permitted next transitions are the intersection of each applicable rule's allowed set, not their union. If the intersection is empty, report that approach as having no legal continuation; do not drop one rule to produce a route.
- Relation matching must use directed edge/segment IDs after barrier splitting and clipping while retaining original OSM way/node refs as provenance.
- Enforce explicit per-label active-state and total search-state budgets. Exceeding a budget returns a distinct constrained-search error; never retry the route without restrictions.

Every discovered relation must receive one status: `compiled`, `unsupported`, `outside_graph`, `ambiguous`, or `invalid`, with reason code and count.

## 6. Conditional restrictions

Preserve raw expression and parse status. Initial grammar only after tests:
- day lists/ranges (Mo-Fr etc.)
- local time windows HH:MM-HH:MM including overnight spans
- explicit region timezone (Chiba: `Asia/Tokyo`)
- date ranges, exceptions and multiple clauses only after exact precedence semantics are implemented.

Evaluation returns `active`, `inactive`, or `unknown`. Unsupported syntax = unknown, never inactive. Route-time semantics must be based on actual ETA architecture. Prefer estimated edge-arrival evaluation only if reliable per-edge ETA and re-evaluation exist; otherwise conservative unknown behavior and no claim of time-aware routing. Test start/end boundaries, midnight, day change, timezone and unsupported text.

## 7. Router expansion contract

For each candidate directed edge:
1. Evaluate dimension/access/oneway/conditional edge constraints.
2. Evaluate via-node transition constraints.
3. Advance relation-local via-way matcher states and reject prohibited sequence completion or only_* continuation.
4. Calculate cost and enqueue next augmented state.

Hard restrictions are not cost penalties. If no compliant path exists return `no_route`; never return a known-invalid fallback. Return diagnostics: rejected edges/turns, unknown constraints, compiled coverage, unsupported coverage and budget/degraded mode.

## 8. Offline schema contract

Add `routingSchemaVersion` independent of app version. Logical sections: graph, edgeConstraints, turnRestrictions/automata, metadata (extract timestamp, source PBF checksum, compiler version, counts). IDs are strings. Loader rejects unsupported schema clearly. V1.6.1/Run #13 packages remain loadable only as explicit legacy coverage mode with no new dimension/via-way claims. Every new payload is in the offline asset manifest and checked for byte count, SHA256 and schema version.

## 9. Implementation order

A. Source gate: select one canonical source. Do not transplant router.js alone; bring graph loader, app, navigation snapping, data manager, tests, service worker/cache and builder as one coherent tree. Keep V1.6.1+patchers as proven build baseline until the consolidated tree passes full CI.

B. Vehicle dimensions: implement tagged parsers in `tools/routing_rules.py`; retain per-edge normalized limits; test parser; add browser profile validation and evaluator; add persistence and detour/no-route/unknown tests.

C. via-node then via-way: harden directed-edge mapping and reason accounting; build relation-local matchers; expand A* state; test overlaps, detours, deviation clearing, same sequence elsewhere, and randomized comparison against independent Dijkstra.

D. Conditional last: implement only after ETA model inspected; test syntax and boundary semantics.

E. Full acceptance: full Chiba PBF, relation count reconciliation, PMTiles, manifest, validator, hashes, browser offline routing and iPhone Safari GPS/turn/airplane-mode tests. No deployment without explicit authorization.

## 10. Simulation findings and corrections

Independent specification-level simulations on 2026-12-06:
- Height parser boundary: `2.1` -> 2.1 m; `6 ft` -> 1.8288 m; `2,1`, `default`, `none`, unsupported suffix, zero and negative -> unparseable; conditional expression -> conditional. Profile below/equal passes, above blocks, missing profile returns unknown.
- A* detour simulation: forbidden via-way sequence is rejected and alternate route selected; no compliant path must remain no_route.
- Duplicate identical relations must not alter route outcome.
- Additional counterexample identified: a global way-history suffix can falsely match the same way sequence away from the relation's actual from/via/to location. Corrected design to relation-local matchers with exact start, directed progress, deviation reset and completion.
- Additional correction: simultaneously applicable only_* allowed-exit sets combine by intersection, not union.
- A single Boolean unknown policy was too underspecified. The runtime must distinguish unknown from pass/block and define explicit route/UI outcome before integration.
- Virtual snap edges require endpoint identity to prevent restriction checks from being bypassed by snapping into the middle of a restricted way.

These are deterministic contract simulations, not production code or complete OSM semantics verification.

## 11. Remaining blockers before implementation begins

- Confirm canonical application source tree and exact full-tree diff against baseline.
- Confirm compiler relation member/edge identity mapping for barrier-split and clipped ways.
- Define exact only_* overlap / relation activation semantics against actual OSM tagging and edge graph.
- Define unknown physical constraint interaction and user override UX.
- Confirm edge ETA and route cost implementation for conditionals.
- Pick and justify A* active-state and overall search-state caps through Chiba-scale benchmarks.
- Define exact legacy schema fallback/cache invalidation.
- Add actual executable simulation fixtures to the repository; the prose results above are not CI tests.

No vehicle dimensions, relation-local via-way automaton or conditional runtime evaluation is claimed implemented.


## Executable V1.6.3 contract fixtures (2026-12-06)
- Added `tests/test_v163_routing_contracts.py` and wired it into `.github/workflows/validate-v162.yml` ahead of the existing legacy static checks.
- Fixtures cover strict numeric unit parsing, malformed/symbolic/conditional values as unknown, exact boundary decisions, intersecting `only_*` exit sets, relation-local matcher deviation reset, sequence reuse after deviation, prohibited-route detours, no-compliant-route behavior, explicit search-budget failure and A* state-key distinction.
- These are independent specification-contract simulations only. They do not import or validate the production integrated router/compiler and must not be presented as feature implementation or proof of full OSM semantics.
- Pending CI execution on the updated PR head; no Chiba PBF rebuild or iPhone Safari test performed by this commit.
