# iPhone NAVI V1.6.3 — Routing constraints implementation contract

Status: DESIGN FROZEN FOR IMPLEMENTATION PLANNING
Date: 2026-12-06 JST
Target: `nakanak0101/iphone-navi-test`
Working branch: `integrate/v1.6.2-source-20261205`
Related review: Draft PR #2
This document defines implementation boundaries and test contracts. It does not claim that the features below are implemented.

## 0. Source-of-truth boundary

- Current reproducible CI input is the official `iphone_navi_v1_6.zip` archive (V1.6.1) plus deterministic patchers.
- The separately supplied integrated bundle is not selected as canonical until its tree and behavior are compared file-by-file with the V1.6.1 archive output.
- Generated Chiba data is a build artifact, not application source.
- Do not change the baseline archive in place. Implement patchers against extracted source, apply twice, and require stable SHA256.
- PRs remain Draft. Do not merge to main or deploy GitHub Pages without explicit user authorization.
- Synthetic graph/unit tests, full Chiba PBF build, browser integration tests and iPhone Safari field tests are separate acceptance gates.

## 1. System decomposition

Keep the following layers separate:

1. OSM ingestion: preserve raw tags needed for restrictions; collect nodes, ways and relations.
2. Graph compiler: create directed road edges, edge attributes, and turn-restriction relation records.
3. Offline serialization: write versioned graph + constraint sidecars (or a compatible versioned payload) with checksums and counts.
4. Browser routing: load graph, validate schema, build vehicle profile and evaluate edge/transition constraints during search.
5. Guidance/UI: expose vehicle profile and explain blocked/unknown constraints without overriding posted signs.

The route engine must be able to reject an edge because of a vehicle restriction and reject a transition because of a turn restriction. These are different predicates and must not be conflated.

## 2. Vehicle profile contract

### 2.1 Canonical units and fields

Use SI units in runtime and serialized data:
- `height_m`: metres
- `width_m`: metres
- `length_m`: metres
- `gross_weight_t`: metric tonnes
- `axle_load_t`: metric tonnes per axle
- `vehicle_class`: enumerated string, initially `motorcar`; future classes are not implied.

Profile fields are optional. Validate every supplied number as finite and > 0, with documented upper bounds. Invalid user input must fail validation, not be silently clamped. Persist profile separately from map data; changing the profile must not require rebuilding or redownloading the region.

### 2.2 OSM inputs to preserve

Candidate edge attributes, retaining original source text for audit:
- `maxheight`, `maxheight:physical`, `maxheight:unsigned`
- `maxwidth`, `maxwidth:physical`, `maxwidth:unsigned`
- `maxlength`, `maxlength:physical`, `maxlength:unsigned`
- `maxweight`, `maxweight:physical`, `maxweight:unsigned`
- `maxaxleload`, `maxaxleload:physical`, `maxaxleload:unsigned`
- `hazmat` and mode-specific `motorcar` access keys only when semantics are explicitly defined and testable.

Do not treat an absent tag as a restriction. Do not treat malformed, unsupported units, symbolic values or conditional syntax as an unrestricted edge. Retain parse status: `known_limit`, `no_limit_tag`, `conditional`, `unparseable`.

### 2.3 Parser rules

- Parse plain numeric metres/tonnes and explicitly supported suffixes only.
- Do not guess units based on locale or magnitude.
- Preserve original OSM string and normalized numeric value.
- Reject negative, zero, NaN, Infinity, malformed strings and unsupported suffixes.
- Define exact handling of `default`, `none`, `unsigned`, `below_default`, `variable`, `agricultural` and `destination` before implementation; these are not interchangeable numeric values.
- A parser must return a tagged result, not a bare number/null:
  `{status, value, unit, raw, sourceKey, reason}`.

### 2.4 Edge evaluation result

For each dimension:
- `pass`: known limit and profile value <= limit (with documented numeric tolerance)
- `block`: known limit and profile value > limit
- `unknown`: conditional or unparseable restriction, or missing required information for a policy decision
- `not_applicable`: no restriction tag for that dimension

Aggregate edge evaluation is a structured result: `pass | block | unknown` plus reasons. A profile with no supplied height may not be declared to fit a known low clearance. Default UI policy must not silently route through a potentially incompatible restriction. The routing policy may allow user override only after explicit warning, never by rewriting the source data.

## 3. Turn restriction model

### 3.1 Why separate transition rules

A `no_left_turn` relation prohibits a specific incoming-to-outgoing transition, not either road in its entirety. A `only_right_turn` relation allows only a specified outgoing transition from the incoming edge. Do not model a turn restriction by deleting a road edge globally.

### 3.2 Canonical relation record

Compile OSM relation data into a versioned record:
```json
{
  "id": "osm-relation-id",
  "type": "no_left_turn",
  "restriction": "no_left_turn",
  "members": {
    "from": [{"type":"way","ref":"..."}],
    "via": [{"type":"node","ref":"..."}],
    "to": [{"type":"way","ref":"..."}]
  },
  "sequence": ["directed-edge-or-way-reference"],
  "mode": "motorcar",
  "condition": null,
  "compileStatus": "compiled|unsupported|outside_graph|ambiguous",
  "reason": null
}
```
This is a logical schema; exact compact serialization may differ. IDs are strings to avoid integer precision and language interoperability problems.

### 3.3 via-node

- Resolve the incoming directed edge on the `from` way terminating at the via node and outgoing directed edge on the `to` way starting at the via node.
- Respect one-way direction and mode/access restrictions.
- Compile prohibited transition pairs for `no_*` rules.
- For `only_*` rules, compile the allowed next-transition set; all other outgoing transitions from the matched incoming state are prohibited.
- If relation members resolve to zero or multiple plausible directed transitions, mark `ambiguous` or `unsupported`; never guess.
- Test reversed ways, bidirectional roads, loops, parallel carriageways, multiple via-node members and overlapping relations.

### 3.4 via-way

- Via-way restrictions require matching an ordered sequence of directed edges/ways across multiple segments.
- The route-search state must retain the relevant matched restriction-prefix state. A single `previousEdge` is insufficient for multi-way sequences.
- Use a compact automaton/trie (or equivalent deterministic prefix matcher) keyed by active restriction sequences.
- Transition: advance matching prefix, reject when a completed prohibited sequence is reached; for `only_*` sequences, reject departures that violate the required continuation while the restriction is active.
- State identity in A*/Dijkstra includes graph node plus restriction automaton state. Reconstruct the parent chain using this augmented state.
- Bound active state growth, deduplicate equivalent prefixes, and expose counters for active restriction states and rejected transitions.
- If state expansion exceeds a configured safety cap, abort the constrained route or report unsupported coverage; do not fall back silently to an unconstrained route.

### 3.5 Relation compilation statuses

Every relation in the extract must be accounted for:
- `compiled`
- `outside_graph`
- `unsupported`
- `ambiguous`
- `invalid`

The build report must publish counts and representative reason codes. No relation is to disappear silently. Existing Run #13 figures (6,897 found; 587 compiled; 1,787 unsupported; 4,504 outside graph) are historical baseline metrics, not acceptance targets.

## 4. Conditional restriction model

Conditional rules are not a string boolean. Preserve expression and evaluate only supported grammar.

Initial grammar proposal:
- rule value followed by ` @ (condition)`
- day ranges (Mo-Fr) and day lists
- local time ranges (HH:MM-HH:MM), including overnight windows
- explicit timezone from region metadata (Japan: Asia/Tokyo)
- date ranges only after exact semantics/tests are implemented
- multiple clauses and exceptions only when precedence is unambiguous

Evaluation input: departure timestamp with timezone, vehicle profile/class, region timezone.
Evaluation output: `active | inactive | unknown`, with parser/version and reason.
- Unsupported grammar => `unknown`, never `inactive`.
- No implicit conversion of conditional rules into permanently allowed roads.
- Time-dependent route evaluation must define whether time is evaluated at departure or estimated arrival at each edge. For an initial safe implementation, evaluate at estimated edge arrival time and re-evaluate after route-time updates; if that is not tractable, do not claim full conditional routing and use conservative block/warn semantics.
- Test boundaries at the start/end minute, midnight crossings, day boundaries, UTC/local conversion, invalid dates and daylight-saving behavior (Japan currently has no DST but parser must not hard-code UTC assumptions).

## 5. Graph and offline payload contract

- Add a schema version independent from app version, e.g. `routingSchemaVersion`.
- Keep stable OSM identifiers as strings.
- Keep edge geometry/connectivity separate from restriction attributes.
- Suggested logical payload:
  - `graph`: nodes and directed edges
  - `edgeConstraints`: dimensions, access, conditional references
  - `turnRestrictions`: relation records / automaton transitions
  - `metadata`: schema version, extract timestamp, source checksum, compiler version, counts
- Every file listed in the offline asset manifest must have size and SHA256 checked.
- Loader must reject unsupported schema versions with a clear message; never guess older/newer layout.
- Backward compatibility: V1.6.1/Run #13 graph without new sidecars continues to load with legacy behavior explicitly labelled as lacking vehicle/turn restriction coverage.

## 6. Router contract

- Keep edge feasibility and turn feasibility as separate functions.
- Route expansion sequence:
  1. identify candidate outgoing directed edge
  2. evaluate edge constraints against vehicle profile/time
  3. evaluate access/oneway and via-node transition restrictions
  4. advance via-way automaton state and reject prohibited completed/continued sequences
  5. compute travel cost and continue A*/Dijkstra
- Cost penalties must not be used to model hard legal/physical prohibitions.
- Parent state and route reconstruction must include augmented restriction state.
- If no compliant path exists, return `no_route`; do not return a known-invalid path as fallback.
- Provide diagnostics: blocked edge counts by reason, rejected turn counts by relation, unknown constraint count, and whether any fallback/degraded mode was used.

## 7. Test contract (minimum before production implementation)

### Vehicle dimensions / weights
1. Known height limit: vehicle below limit passes; above limit blocks.
2. Exact boundary passes with defined tolerance.
3. Missing profile dimension + known limit returns unknown, not pass.
4. Plain numeric and supported unit suffix parse correctly.
5. Unsupported suffix, negative, zero and malformed values return unparseable.
6. OSM mode-specific value overrides generic parent only according to documented precedence.
7. Conditional maxheight is not treated as static maxheight.
8. Edge with no restriction remains not_applicable.
9. Multi-dimension case blocks if any dimension blocks.

### Turn restrictions
1. `no_left_turn` rejects only the prohibited transition; both roads remain usable elsewhere.
2. `only_right_turn` permits the required transition and rejects alternatives from the same incoming state.
3. Reversed one-way direction does not match the relation incorrectly.
4. via-way multi-edge sequence rejects the prohibited path.
5. A nearby but different sequence remains routable.
6. Overlapping restrictions preserve all active automaton states.
7. Ambiguous relation is reported, not guessed.
8. Route reconstruction is correct when the same graph node is reached with different automaton states.
9. State cap failure is explicit, never an unconstrained fallback.

### Conditional
1. Weekday rule active/inactive on each boundary.
2. Overnight window across midnight.
3. Local timezone conversion.
4. Unsupported clause returns unknown.
5. Multiple clauses precedence and exception behavior.
6. Arrival-time evaluation across the restriction start/end boundary.

### Regression / compatibility
1. Existing V1.6.1 routing fixtures remain unchanged when new constraints are absent.
2. Search, POI/address coordinate and map payload unaffected.
3. Old offline package loads with an explicit coverage warning.
4. Manifest hashes and build report match actual generated files.
5. Patcher apply-twice SHA256 is stable.

## 8. Proposed file-level implementation map

The following map is intentionally a contract; verify exact extracted paths and symbols before editing:
- `tools/routing_rules.py`: reusable OSM tag parsing and relation classification helpers; no browser runtime dependencies.
- `tools/build_region.py`: collect raw edge constraints and relation members, resolve directed edges after graph topology is available, emit build counters/reason codes.
- `js/osm-graph.js`: preserve/parse expanded graph schema only if graph mapping is owned here.
- Browser route-search module (must identify exact file/symbol in extracted ZIP before patch): add profile evaluation and augmented transition state. Do not create a guessed path.
- `tools/create_offline_asset_manifest.py` and release validator: include and validate constraint payload files/checksums.
- Service Worker/cache version: bump only when runtime shell/data contract changes; old cache migration/eviction must be tested.
- New patcher(s) plus fixture tests: patch clean V1.6.1 archive deterministically and safely.

## 9. Implementation order / exit criteria

Phase A — source mapping:
- Extract and inventory the full V1.6.1 ZIP and integrated bundle.
- Identify exact browser router entry points, graph data contract, relation parser/compiler, build report and manifest.
- Produce file-level source provenance map and choose one canonical tree.
- Exit: no unknown path/symbol assumptions remain.

Phase B — data model:
- Add tagged parser results for dimensions/weights and relation record schema.
- Unit tests cover every parser state and relation status.
- Exit: deterministic JSON fixture outputs and parser tests pass.

Phase C — graph compiler:
- preserve edge constraints and compile via-node relations; add counters and reason codes.
- Exit: synthetic multigraph fixtures and Chiba build-report accounting pass.

Phase D — browser routing:
- edge checks and via-node transitions first; via-way automaton next.
- Exit: all transition/state reconstruction tests pass, no unconstrained fallback.

Phase E — conditional routing:
- Implement only after exact timing/cost architecture is known.
- Exit: boundary/timezone/arrival-time tests pass.

Phase F — release validation:
- full Chiba PBF generation, manifest/validator, package hash checks, browser offline integration, then iPhone Safari tests.
- Exit: independent acceptance gates pass. No Pages deploy without explicit authorization.

## 10. Open design decisions that must be settled by source inspection

1. Does current route engine use plain node-state A*, edge-state A*, or another formulation?
2. Does the graph preserve way IDs and OSM node IDs per directed edge?
3. How are turn restriction `from`/`to` ways mapped after way segmentation at barriers or region clipping?
4. Are relation members collected today, and at what stage are missing members resolved?
5. Does the runtime estimate time per edge, or only total route cost/distance?
6. What are the current edge serialization and graph loader boundaries?
7. Which separately supplied bundle is the latest authoritative integrated source, and how does its route engine compare with the ZIP?

No implementation should begin until these are answered from actual source files.
