# iPhone NAVI V1.6.3 Routing Constraints — Implementation-Ready Specification

Updated: 2026-12-06 JST
Status: source mapping and design prepared; advanced feature implementation not started.
Target: nakanak0101/iphone-navi-test
Branch: integrate/v1.6.2-source-20261205
Review: Draft PR #2

## Evidence-based source mapping

The successful Chiba package workflow currently uses the official V1.6.1 archive plus deterministic patchers. Keep this as the proven build baseline until a single consolidated source tree has passed CI and real package validation.

Inspected integrated archives:
- iPhone-NAVI-V1.6.2-Integrated-Source.zip (SHA256 57e05d48800006fcbe0deb2fc94324feee4335cc6295e4ccf5676641b13100c4)
- iphone_navi_v1_6_2_integrated.zip (SHA256 00a6558c3768defb99bb5213b282476499c22753aecd1af8bba5a6c5468805b6)

The extracted copies contain byte-identical main source files: js/router.js, js/osm-graph.js, tools/build_region.py, tools/routing_rules.py, tests/router.test.js and tests/turn-restriction-optimality.test.js. Both identify as V1.6.2 source candidate. The bundled build/test notes explicitly say real Chiba PBF, Pages deployment and iPhone Safari field checks had not been completed at the time of that handoff.

## Current integrated router/compiler facts

- js/router.js: NaviRouter.findPath, transitionAllowed, pathStats, buildInstructions, prepareGraph.
- Current A* state identity is effectively (node, incomingWay, incomingFromNode). This supports the candidate's tested via-node rules, but not ordered via-way sequences.
- js/osm-graph.js builds directed adjacency, preserves edge attributes through object spread, normalizes way_id and loads turnRestrictions.
- tools/routing_rules.py compile_way_segments emits directed edge data including way_id, speed, highway, toll, bridge, tunnel and layer.
- tools/routing_rules.py compile_turn_restriction currently supports one from-way, one via-node and one to-way. via-way, multiple via-node and conditional turn restrictions are unsupported.
- tools/build_region.py collects relation members, calls compile_turn_restriction in relation callback, builds graph nodes from ways later and counts compiled/unsupported/outside-graph rules.
- js/navigation.js creates virtual edges for GPS/destination snapping and retains restrictionFrom/restrictionTo endpoint identity. New routing state must preserve this behavior.
- js/app.js displays compiled/unsupported/outside-graph counts.

## Locally executed candidate tests

Against the extracted integrated candidate:
- node tests/router.test.js — PASS.
- node tests/turn-restriction-optimality.test.js — PASS; 500 randomized start/goal queries in fastest and shortest modes against independent Dijkstra, plus same-way U-turn and multiple only-turn cases.
- node tests/astar-optimality.test.js — PASS; 600 randomized directed-network cases against independent Dijkstra.
- node tests/osm-graph.test.js — PASS; graph conversion, attributes, snapping, POI search, toll avoidance and indexed-vs-brute-force nearest checks.
- python -m unittest discover -s tests -p routing_rules_test.py -v — PASS; 6 tests.

These are synthetic/software tests only. They do not prove real Chiba PBF restriction completeness or iPhone Safari operation.

## Vehicle profile contract

Canonical runtime/serialized units:
- height_m: metres
- width_m: metres
- length_m: metres
- gross_weight_t: metric tonnes
- axle_load_t: metric tonnes per axle
- vehicle_class: initially motorcar

Fields are optional. Supplied values must be finite and positive; reject malformed, zero, negative, NaN and Infinity values. Do not silently clamp. Store profile in settings/IndexedDB separately from region map data so a profile change does not require a map redownload.

Compiler should preserve and interpret these OSM tags:
- maxheight, maxheight:physical, maxheight:unsigned
- maxwidth, maxwidth:physical, maxwidth:unsigned
- maxlength, maxlength:physical, maxlength:unsigned
- maxweight, maxweight:physical, maxweight:unsigned
- maxaxleload, maxaxleload:physical, maxaxleload:unsigned

Do not add other vehicle-class tags until their semantics are documented and tested. Define accepted numeric formats/suffixes explicitly. Never infer units from magnitude. Symbolic values (default, none, unsigned, below_default, variable, agricultural, destination) must not be treated as numeric limits or unrestricted by guesswork.

Parser result must be tagged, not a bare number/null:
{status: known_limit|no_limit_tag|conditional|unparseable, value, unit, raw, sourceKey, reason}.

Dimension result:
- pass: known limit and profile dimension within documented tolerance.
- block: known limit and profile dimension exceeds it.
- unknown: conditional/unparseable limit or missing profile dimension needed for the decision.
- not_applicable: no restriction tag.
Aggregate: block if any dimension blocks; otherwise unknown if any applicable dimension is unknown; otherwise pass/not_applicable. Default routing must not silently treat unknown as unrestricted. Any override requires an explicit warning and must not rewrite source data.

## Turn restriction model

Preserve relation ID, full from/to/via member lists (type/ref/role), restriction kind/value, mode/except applicability, raw conditional expression, compile status and reason code. Keep IDs as strings.

via-node:
- Resolve incoming directed from-way edges ending at via node and outgoing to-way edges starting at via node.
- Respect one-way direction, parallel carriageways and virtual snapped-edge endpoint identities.
- no_* rejects only the matched transition; it must not remove either road globally.
- only_* forms an allowed exit set for the matched incoming approach; reject other exits.
- Ambiguous/missing mappings are reported as ambiguous/unsupported. Never guess.

via-way:
- Match ordered directed edge sequences through each via way.
- Extend A* state with active restriction automaton/trie prefix state in addition to node/incoming-edge context.
- State key, closed set, g-score, predecessors and route reconstruction all include restriction state.
- no_* rejects the completed forbidden sequence.
- only_* enforces required continuation while active.
- Preserve overlapping rule states; no first-match shortcut.
- Apply a configurable state cap. Exceeding it must return explicit constrained-search failure, never silently retry unconstrained.

Every relation found must get one disposition: compiled, unsupported, outside_graph, ambiguous or invalid, with reason code. Relation counts are metrics, not targets.

## Conditional restrictions

Retain raw expression and parser status. Implement only tested grammar:
- day lists/ranges (Mo-Fr etc.)
- local HH:MM-HH:MM windows, including overnight ranges
- explicit region timezone (Chiba: Asia/Tokyo)
- date ranges and multiple clauses only after exact precedence/exception semantics have tests.

Evaluation returns active/inactive/unknown. Unsupported syntax is unknown, never inactive. Determine time semantics from actual route ETA architecture before implementation. Prefer estimated edge-arrival-time checks only if runtime can produce/recompute them reliably. Otherwise retain conservative handling and do not advertise full conditional routing.

## Route expansion contract

For each candidate directed edge:
1. Evaluate edge dimensional/conditional constraints against vehicle profile.
2. Evaluate access and one-way.
3. Evaluate via-node transition constraints.
4. Advance via-way automaton and reject prohibited sequences/only_* violations.
5. Compute cost and enqueue augmented state.

Hard restrictions are not cost penalties. If no compliant route exists return no_route; never return a known-invalid path as fallback. Emit diagnostics for rejected edges/turns, unknown constraints, unsupported coverage and degraded modes.

## Offline schema

Add routingSchemaVersion independent of app version. Logical sections:
- graph (nodes + directed edges)
- edgeConstraints
- turnRestrictions / automaton transitions
- metadata (schema version, extract timestamp, PBF checksum, compiler version and counts)

Loader rejects unknown schema versions. V1.6.1/Run #13 assets remain loadable only as an explicit legacy coverage mode. Manifest and release validator must check every new payload's byte count, SHA256 and schema version.

## Implementation order

A. Canonical source gate:
- Choose integrated V1.6.2 tree or V1.6.1 archive-plus-patchers after file-level comparison.
- Do not transplant router.js alone; bring graph loader, app, navigation overlays, data manager, tests, shell and cache version coherently.
- Retain V1.6.1+patchers as successful build baseline until coherent source CI succeeds.

B. Vehicle constraints first:
- Add tagged OSM value parsers to tools/routing_rules.py.
- Preserve normalized constraints on each directed edge.
- Add Python parser tests, then browser profile validation/evaluator, persistence and route detour/no-route tests.

C. Turn constraints:
- Harden via-node relation-to-directed-edge mapping and status reporting.
- Add multi-way sequence compiler fixtures.
- Implement via-way automaton and expand A* state; compare randomized tests against independent Dijkstra.
- Test virtual GPS/destination edges, parallel roads, loops and overlapping only_* rules.

D. Conditional rules last:
- Only after route departure/arrival timing code is mapped.
- Fuzz supported parser grammar and malformed/unsupported cases.

E. Acceptance:
- Full Chiba PBF build and relation accounting.
- Offline manifest, PMTiles verify, release validator and package digest.
- Browser offline route integration.
- iPhone Safari GPS, barrier avoidance, restricted turns and airplane-mode relaunch.
- No Pages deployment without explicit authorization.

## Unresolved implementation decisions

- Canonical application source archive.
- Exact supported units/symbolic OSM values.
- only_* overlap automaton representation.
- Conditional rule ETA semantics.
- State-cap/performance budget on Chiba graph.
- Policy for unknown profile values where physical limits are present.
- Mapping original OSM way IDs to barrier-split/region-clipped directed edges.
- Legacy schema/cache migration behavior.

Vehicle dimensions, via-way automaton and conditional runtime evaluation are not implemented by this specification.
