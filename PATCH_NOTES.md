# V1.6.2/V1.6.3 improvement backlog and verification status

The original V1.6.1 ZIP remains the baseline application source. The integration branch applies repeatable, tested patches during CI; do not treat experiment-only code as production behavior.

## Implemented and verified on the integration branch
- Vehicle barrier filter for ordinary motor vehicles, with specificity order motorcar > motor_vehicle > vehicle > access; default unknown barriers and conditional access fail closed.
- Barrier patcher idempotence and Collector callback regression tests.
- Japanese address/POI search patch and regression checks against extracted V1.6.1 source.
- Service Worker regional cache isolation patch.
- Graph memory conversion/spatial-index optimization, download storage preflight and persistence-status patch.
- NAVICSR1 experimental builder/loader with strict header/section bounds and typed-array validation. v1 header is 296 bytes, including 4 bytes of 8-byte alignment padding.
- Manifest SHA-256/file-size cross-checks for generated CSR binary and source artifact.
- Typed-state Dijkstra grid benchmark and randomized equivalence comparison against Map/Set reference; exact-budget goal and exhausted-frontier boundary tests.
- Runtime CI Run #72 on commit f888d6a354202e5b62e506278139f8a1059564cd passed all runtime validation steps.

## Experimental-only / not production-enabled
- CSR typed-array graph and Dijkstra remain experimental. The production PWA continues using the verified JSON routing graph.
- NAVICSR1 manifest SHA-256 protects artifact handling during build validation. The binary itself does not currently embed or verify a payload digest in the iPhone loader; header field 60 only identifies the checksum algorithm. A real in-format digest needs a versioned format change and corruption tests.
- CSR binary currently omits road names, route geometry and GPS spatial index.
- CSR binary does not encode via-way restrictions, conditional turn restrictions/access, vehicle dimensions or weights.
- The compiler reports but skips turn-restriction relations whose via-node or way references cannot be resolved. The app must not interpret omitted restrictions as proof that a road is unrestricted.
- Zero-heuristic typed-state search is Dijkstra, not A*.

## Chiba full package status
- The latest Chiba workflow Run #72 was still in progress at the last verified check. It had passed dependency installation, V1.6.2 vehicle barrier patch and Collector tests; the V1.6.1 JavaScript regression step was in progress.
- Chiba PMTiles, routing graph, POI/address indexes, completed package artifacts and full build success have not yet been confirmed.
- Older attempts for superseded commits were cancelled and are not valid results for the current branch head.

## Memory and iPhone acceptance gates
For the observed Chiba graph (1,941,701 nodes, 4,166,791 directed edges, 353 restricted via nodes, 575 restriction rows):
- Fixed CSR arrays: 98,311,232 bytes.
- Dijkstra g-score + parent arrays: 50,001,504 bytes.
- These are exact typed-array byte counts only. They exclude heap capacity/representation, browser/app/runtime overhead, map/POI/address data, downloaded data retained in other stores and temporary copies.
- Scenario estimates are not measured iPhone Safari memory. Measure builder peak RSS on CI and, later, browser memory/behavior on physical iPhone.

Physical iPhone acceptance still requires:
1. Download the Chiba package online in Safari and confirm completion.
2. Relaunch in airplane mode and confirm map rendering.
3. Verify Japanese address and POI searches.
4. Verify route calculation and vehicle barrier avoidance.
5. Measure foreground GPS behavior, tab suspension/reopen, IndexedDB persistence and iOS storage eviction/recovery.
6. Record device model, iOS version, package size, free storage before/after, elapsed load/search/route times and observed memory/termination behavior.

## Next steps
1. Finish the real Chiba offline package build and inspect final counts, PMTiles validation, output sizes, manifests and downloadable artifacts.
2. Measure build wall time and peak RSS, comparing to the previous baseline where available.
3. Prepare a reproducible iPhone Safari test checklist and record device observations separately from CI tests.
4. Extend via-way and conditional restriction handling only with defined OSM semantics, compiler representation, explicit unsupported-relation counters and route-equivalence tests. Unknown restriction forms must fail closed or be reported as unsupported, never silently relaxed.
5. Consider a future NAVICSR format version with an embedded payload digest, explicitly defined covered byte range, verifier and corruption fixtures.

## Development discipline
- Read the actual extracted V1.6.1 source before patching; avoid guessing ZIP internals.
- Keep updates additive, small and regression-tested.
- Do not switch production routing from JSON to CSR before full differential, memory, browser and physical iPhone verification.
- Keep PR #2 Draft; do not merge or deploy/publish Pages in this integration work.
