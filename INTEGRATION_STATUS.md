# iPhone NAVI V1.6.2 integration status

Updated: 2026-12-05 JST

## GitHub state
- Integration branch: integrate/v1.6.2-source-20261205
- Baseline: improve/routing-barriers-v162 commit 7b37828348aa2992005b256f5e2dd232b319b1df
- Integration status commit: 0dec0cfce3500d1c1cf2af5839b0757da7200e80
- PR #1 remains Draft. This branch is separate.
- No merge to main, no Pages upload/deploy.

## Important architecture decision
This workspace retains the existing V1.6.1 ZIP + deterministic patcher approach. The extracted app tree supplied in the separate integrated ZIP is not yet the official repository source tree. This avoids mixing two competing source-of-truth layouts or applying the same changes twice.

## Current implementation state
- Vehicle barrier routing is applied to the V1.6.1 archive by tools/apply_routing_barrier_patch.py.
- Japanese address / POI search is specified by tests/address-search-regression.test.js, but the repository must include a search patcher and wire it into CI before claiming the feature is integrated.
- The source-validation workflow is intended to be no-deploy; it must only run software tests and report missing offline-release inputs.

## Release blockers
- Vendor runtime files (MapLibre, PMTiles and basemap package) are not confirmed present in the base archive.
- Offline glyph/sprite manifest and payloads are not confirmed complete.
- Chiba map/road graph/POI/address data are not confirmed complete.
- Service Worker and manifest consistency must be checked against the actual integrated app tree.
- No iPhone Safari field verification (GPS, offline relaunch, route calculation, barrier avoidance).

## Acceptance gates
1. Japanese search patch applies once and re-applies without changing bytes.
2. Search tests pass against the patched app extracted in CI.
3. Barrier patcher and Collector tests pass against the same extracted app.
4. JavaScript, Python, syntax and shell checks pass.
5. Chiba PBF build creates all expected outputs and build report.
6. PMTiles verify, offline asset manifest and release validator all pass.
7. iPhone Safari real-device tests pass before describing it as release-ready.
