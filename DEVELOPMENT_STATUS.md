# iPhone NAVI — current development status

Last updated: 2026-12-07

## Baseline and guardrails
- Repository: nakanak0101/iphone-navi-test
- Source archive: iphone_navi_v1_6.zip (V1.6.1 baseline)
- Integration branch: integrate/v1.6.2-source-20261205
- PR #2 targets improve/routing-barriers-v162 and must remain Draft until explicitly approved.
- Do not merge, publish GitHub Pages, or deploy from this integration work.
- The production PWA continues to use the verified JSON routing graph. NAVICSR1 remains experimental and is not wired into production.

## Verified on current branch
- Runtime workflow Run #72, commit f888d6a354202e5b62e506278139f8a1059564cd: SUCCESS.
- Runtime Run #72 passed V1.6.1 JavaScript regression, vehicle-barrier patch/Collector integration, Japanese search patch, Service Worker cache isolation, graph memory/spatial-index patch, download preflight, storage persistence, CSR memory estimate, NAVICSR1 builder/loader, typed-array CSR graph, deterministic-grid Dijkstra benchmark, randomized differential routing comparison, V1.6.3 spec-only routing simulations, Python compilation and static checks.
- NAVICSR1 header validation accepts the defined 296-byte v1 header (292-byte descriptor table padded to an 8-byte boundary); rejects 292-byte unpadded and 304-byte extended headers.
- CSR memory estimate for the observed Chiba graph counts (1,941,701 nodes, 4,166,791 directed edges, 353 restricted via nodes, 575 restriction rows): fixed CSR arrays 98,311,232 bytes; Dijkstra g-score + parent arrays 50,001,504 bytes, excluding heap, object/runtime overhead, map/POI/address datasets and any input copy.
- Builder manifest SHA-256 and file size are asserted against the produced binary/source in builder tests. The NAVICSR1 binary itself does NOT currently embed or validate a payload checksum in the iPhone loader; header field 60 identifies SHA-256 encoding but is not a payload digest.

## Chiba package build status
- Latest observed Chiba workflow Run #72: IN_PROGRESS at 2026-12-07 04:17 UTC; dependency setup and vehicle barrier patch/Collector tests passed; legacy JavaScript test step was in progress at last check.
- The workflow had not yet reached Chiba map/routing/POI/address generation at that observation.
- No completion, package artifact, or full Chiba offline package success has been confirmed. Do not mark it successful until the final workflow conclusion and artifacts are inspected.
- Older Chiba attempts associated with replaced commits were cancelled and do not count as failures or successes for current HEAD.

## Known experimental / production limitations
- Typed-state Dijkstra uses a zero heuristic: it is Dijkstra, not A*.
- CSR binary omits road names, route geometry and GPS spatial index; current schema does not encode via-way or conditional turn restrictions, or vehicle dimensions/weight.
- CSR binary builder skips turn-restriction relations whose via-node/from-way/to-way cannot be resolved, and reports skipped counters. Production JSON remains authoritative.
- Runtime validation is CI simulation, not iPhone Safari device proof. GPS, route, package download, offline relaunch, IndexedDB persistence/eviction, thermal and memory behavior still require physical iPhone tests.
- No GitHub Pages deployment or public release is authorized by this integration work.

## Next acceptance gates
1. Finish Chiba offline package generation and inspect node/edge/POI/address counts, map tiles, archive byte size, validator output and artifacts.
2. Measure actual CSR builder wall time and peak RSS; run memory scenarios, but label estimates separately from measured device/browser memory.
3. Prepare an iPhone Safari test checklist covering online first download, airplane-mode reload, map display, address/POI search, route calculation, GPS foreground behavior, storage persistence/eviction and recovery.
4. Extend routing restrictions only when OSM semantics, parser/compiler output, and reference-vs-experimental route behavior have regression evidence. Unknown/unhandled restriction forms must not silently become unrestricted.
5. A payload checksum for NAVICSR1 requires a versioned format change (digest placement/covered byte range/verification behavior) and dedicated corruption tests before adoption.

## Development discipline
- Inspect source and CI logs before making claims.
- Keep changes small, additive, and regression-tested.
- Do not change the production routing engine or enable CSR without full differential, memory, browser and iPhone validation.
- Do not publish, deploy, or merge PR #2.
