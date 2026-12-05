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
