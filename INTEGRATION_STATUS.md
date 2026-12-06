# iPhone NAVI V1.6.2 integration status

Updated: 2026-12-05 JST

## GitHub state
- Integration branch: integrate/v1.6.2-source-20261205
- Baseline: improve/routing-barriers-v162 commit 7b37828348aa2992005b256f5e2dd232b319b1df
- Latest verified integration commit: cb81e203c957e2a9a6b0f73eb2c35df6332b11b0
- PR #1 remains Draft and is the existing barrier-routing review PR.
- No merge to main, no Pages upload/deploy.

## Architecture
- CI extracts the V1.6.1 baseline ZIP and applies deterministic V1.6.2 patchers.
- This avoids mixing the separate integrated ZIP's distinct app-tree architecture into the official source baseline.

## Implemented and CI-verified
- Vehicle barrier routing: access-specificity policy, barrier-node collection, routing-only graph splitting, and fail-closed handling for node callbacks arriving after way callbacks.
- POI/address source coordinates are preserved while route graph geometry is split at blocked barrier nodes.
- Japanese address/POI search patch: normalization, aliases/readings, address/postcode matching, scoring and cache.
- Barrier patcher idempotence and Collector regression tests.
- V1.6.1-compatible JavaScript tests, Japanese search regressions, Python and shell static checks.
- Build report warning now accurately states that motor-vehicle-blocking barrier nodes are excluded, while vehicle dimensions/weight limits remain unmodeled.

## Latest successful build
- Workflow: V1.6.2 Chiba offline build and validation
- Run #12: 47509101911
- Commit: cb81e203c957e2a9a6b0f73eb2c35df6332b11b0
- Result: all 17 workflow steps succeeded.
- Artifact: iphone-navi-chiba-offline-package
- Artifact ID: 15929356251
- Artifact SHA256: fe7157c1e98d120af1909fd4916b084bc831288abf834fd7d48169369011292c
- Artifact size: 187,928,892 bytes (GitHub artifact metadata; local ZIP 180 MiB)
- Retention expiry: 2026-12-19

## Chiba output inventory
- Routing graph: 1,941,665 nodes; 4,166,717 directed edges
- POI records: 90,540
- PMTiles: 98,887,652 bytes; PMTiles v3 magic verified
- Routing gzip: 77,177,956 bytes
- POI gzip: 4,801,464 bytes
- Address gzip: 502,178 bytes
- Turn restriction relations found: 6,897
- Compiled: 587; unsupported: 1,787; outside graph: 4,504
- Unsupported access ways skipped: 21,265
- Unsupported oneway ways skipped: 126

## Package verification (local download of Run #12 artifact)
- ZIP integrity test passed.
- All 1,044 offline asset manifest entries resolve to files in the ZIP.
- Runtime essentials present: index.html, manifest.webmanifest, sw.js, MapLibre JS/CSS, PMTiles JS, basemaps.js and offline-assets.json.
- Routing/POI/address gzip files decompress and parse-prefix checks pass.
- Their sizes and SHA256 values match build-report.json.
- PMTiles header begins with PMTiles v3 magic.
- Local ZIP SHA256 matches GitHub artifact digest.

## Known limitations / release blockers
- via-way and conditional turn restrictions are not compiled.
- same-way non-U-turn restrictions are unsupported due ambiguous turn geometry.
- vehicle-specific dimensions and weight limits are not modeled.
- conditional access and conditional one-way roads are conservatively skipped.
- The official repository baseline remains V1.6.1 with deterministic CI patchers; a consolidated standalone V1.6.2 source ZIP has not yet been established.
- Some application-tree tests are not part of the V1.6.1 CI set because their referenced modules are absent from that baseline archive.
- No iPhone Safari field verification yet: GPS, offline relaunch, route calculation, barrier avoidance, and real navigation behavior remain unverified.
- No Pages deployment.

## Acceptance gates
1. CI patcher and Collector tests pass.
2. Japanese search and V1.6.1-compatible JS regressions pass.
3. Python, shell, and static checks pass.
4. Chiba PBF build, offline asset manifest, and release validator pass.
5. Downloaded artifact integrity, runtime asset inventory, gzip payloads and report checksums pass.
6. Consolidated-source review remains open.
7. iPhone Safari real-device validation must pass before describing the app as release-ready.

Real-world traffic restrictions and road signage always take precedence.

## Run #13 package verification and next engineering phase
- Workflow Run #13: https://github.com/nakanak0101/iphone-navi-test/actions/runs/47516233567
- Commit: 6d70290379199d1e4b012d3b4b52e0b329b683ef
- Result: workflow completed successfully.
- Artifact ID: 15932603200
- Artifact SHA256: 4ab67b4a74fe88a06e140e833e9f28971555d09732ef05d1e9ae37cc3cc50661
- Artifact size: 187,928,899 bytes.
- Local download SHA256 matched GitHub artifact digest; ZIP integrity test passed (1,112 entries).
- Build-report inventory: 1,941,665 graph nodes; 4,166,717 directed edges; 90,540 POIs; PMTiles 98,887,652 bytes; routing gzip 77,177,956 bytes; POI gzip 4,801,464 bytes; address gzip 502,178 bytes.
- Restriction inventory: 6,897 relations found; 587 compiled; 1,787 unsupported; 4,504 outside graph.

## Next engineering phase (design gates; implementation not yet claimed)
1. Vehicle profile: define explicit units and validation for height, width, length, gross weight, axle load and vehicle class. Match OSM maxheight/maxwidth/maxweight/maxaxleload and related signed/unsigned variants. Unknown restrictions must not be silently treated as unrestricted; use a configurable conservative policy and explain whether a route is blocked, warned or unknown.
2. Turn restrictions: represent via-node restrictions as directed transition constraints (incoming edge -> outgoing edge), not by deleting an entire way. Add via-way restrictions as ordered edge-sequence constraints and use path-state expansion so A*/Dijkstra can reject forbidden transitions. Preserve only restrictions confidently mapped to the local graph; report unresolved cases explicitly.
3. Conditional restrictions: store condition expressions and evaluate only supported clauses against departure time, timezone and vehicle profile. Unsupported syntax must remain unknown/conservative rather than being silently allowed. Do not claim time-aware behavior until parser tests cover weekdays, time ranges, date ranges and exceptions.
4. Source consolidation: establish one canonical source tree and reproducible build. Compare the official V1.6.1 ZIP plus deterministic patches with the separately supplied integrated source tree; document file-level provenance and behavior differences before selecting the canonical tree. Preserve generated data separately from application source.
5. Validation: synthetic graph tests for height/weight limits, access precedence, via-node and via-way restrictions, conditional schedule boundaries, unknown values, detours and no-route outcomes. Then rebuild Chiba and run browser/device checks. No deployment until acceptance gates pass.

The above is a design roadmap, not a statement that these features are already implemented. iPhone Safari real-device checks remain outstanding.


## 2026-12-06 counterexample review / simulation
- Re-read the current V1.6.3 implementation spec and checked the live PR HEAD. PR #2 remains Draft/open/unmerged.
- Independent parser/decision simulation: plain `2.1` (height) is interpreted only as the documented default metres; `6 ft` converts to 1.8288 m; decimal comma, symbolic values, unsupported suffixes, zero and negative values are unparseable; conditional text stays conditional. Profile below/equal limit passes, above blocks, missing profile returns unknown.
- Independent route-state simulation: a prohibited ordered way sequence is rejected and a legal detour is selected; no-compliant-path must remain no_route. Duplicate identical no/only relations preserve result.
- Counterexample found and spec corrected: global rolling way-history suffixes can falsely trigger a via-way restriction at an unrelated location where the same way-ID sequence appears. Use relation-local matchers with exact directed from start, via progression, to completion, and deviation reset.
- Additional correction: concurrently applicable only_* relation exit sets are intersected, not unioned. Empty intersection means no legal continuation.
- Additional correction: unknown physical limits must remain a distinct status; do not silently map unknown to pass. UI/route outcomes require explicit policy.
- Additional correction: A* identity, closed set, g-score and parent reconstruction all include active relation-local matcher states; state-budget overflow must fail explicitly and never retry unrestricted.
- Important: simulations were independent specification-level checks, not tests against the production route engine or real PBF. No advanced feature implementation is claimed.
- New spec commit: 541231f99854d4c9177b6db2bf66bfaf4fad6f40.


## Executable V1.6.3 contract fixtures (2026-12-06)
- Added `tests/test_v163_routing_contracts.py` and wired it into `.github/workflows/validate-v162.yml` ahead of the existing legacy static checks.
- Fixtures cover strict numeric unit parsing, malformed/symbolic/conditional values as unknown, exact boundary decisions, intersecting `only_*` exit sets, relation-local matcher deviation reset, sequence reuse after deviation, prohibited-route detours, no-compliant-route behavior, explicit search-budget failure and A* state-key distinction.
- These are independent specification-contract simulations only. They do not import or validate the production integrated router/compiler and must not be presented as feature implementation or proof of full OSM semantics.
- Pending CI execution on the updated PR head; no Chiba PBF rebuild or iPhone Safari test performed by this commit.
