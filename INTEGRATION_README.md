# iPhone NAVI — V1.6.2 integration workspace

This is a validation workspace and downloadable test build, not a published release.

- Source baseline: `iphone_navi_v1_6.zip` (V1.6.1 archive)
- Vehicle barrier routing: applied by `tools/apply_routing_barrier_patch.py`
- Japanese address/POI search: applied by `tools/apply_search_patch.py`
- GitHub Actions: `.github/workflows/validate-v162.yml` (validation and artifact only; no Pages deployment)

## Current verified state

The latest successful full build is Run #12:
- All 17 GitHub Actions steps passed.
- Chiba routing graph contains 1,941,665 nodes and 4,166,717 directed edges.
- The build contains 90,540 POI records and Chiba PMTiles v3.
- The generated offline asset manifest contains 1,044 entries.
- The generated package was downloaded and checked for ZIP integrity, runtime assets, gzip decompression, file sizes and SHA256 checksums.

See `INTEGRATION_STATUS.md` for the run ID, artifact digest, detailed inventory, known limitations and remaining validation gates.

## Source architecture

The full integrated ZIP supplied separately has a different source-tree architecture and has not yet been transplanted into the official repository baseline. The current workspace intentionally uses the V1.6.1 archive plus deterministic patchers, avoiding two competing source-of-truth trees.

## Remaining release blockers

- via-way and conditional turn restrictions are not compiled.
- same-way non-U-turn restrictions remain unsupported.
- vehicle-specific dimensions and weight limits are not modeled.
- conditional access and conditional one-way roads are conservatively skipped.
- iPhone Safari field testing is still required for GPS, offline relaunch, route calculation and barrier avoidance.
- A consolidated standalone V1.6.2 source archive and complete source-tree integration review remain outstanding.

This package is for validation and testing. Do not treat it as release-ready for offline navigation until the remaining gates in `INTEGRATION_STATUS.md` pass.
## Run #13 and next engineering phase
Run #13 succeeded and its 187,928,899-byte artifact was downloaded. Local SHA256 matches the GitHub digest and ZIP integrity passed (1,112 entries). This confirms artifact identity and archive integrity, not real-device navigation correctness.

The next phase is scoped around vehicle profiles (dimensions/weight), transition-state turn restrictions (including via-way), explicitly bounded conditional-rule evaluation, and consolidation to one canonical source tree. Unknown restriction values must not silently become unrestricted. See `INTEGRATION_STATUS.md` for detailed design gates and current counts.


## Counterexample review (2026-12-06)
The routing spec was revised after deterministic parser and graph-state simulations. Key safeguards now explicit: relation-local via-way matchers (not global path suffix history), only_* overlap by allowed-exit intersection, unknown vehicle constraints stay distinct from pass, and state-cap overflow cannot fall back to unrestricted routing. These remain specification/simulation results, not production implementation or live Chiba PBF verification.


## Executable V1.6.3 contract fixtures (2026-12-06)
- Added `tests/test_v163_routing_contracts.py` and wired it into `.github/workflows/validate-v162.yml` ahead of the existing legacy static checks.
- Fixtures cover strict numeric unit parsing, malformed/symbolic/conditional values as unknown, exact boundary decisions, intersecting `only_*` exit sets, relation-local matcher deviation reset, sequence reuse after deviation, prohibited-route detours, no-compliant-route behavior, explicit search-budget failure and A* state-key distinction.
- These are independent specification-contract simulations only. They do not import or validate the production integrated router/compiler and must not be presented as feature implementation or proof of full OSM semantics.
- Pending CI execution on the updated PR head; no Chiba PBF rebuild or iPhone Safari test performed by this commit.



## iOS / Safari minimum-version note (2026-12-20)

The Chiba offline routing loader uses the browser `DecompressionStream` API with gzip. The current compatibility target for this API is **iOS 16.4 or later**. This is an API-level requirement only; it does not by itself certify that the complete application, MapLibre/PMTiles integration, Service Worker, IndexedDB storage, offline relaunch, or large Chiba graph works correctly on every iOS 16.4+ device.

- iOS 16.4 or later: minimum candidate for the gzip-decompression path; full-app support remains subject to device testing.
- Earlier iOS versions or browsers without `DecompressionStream`: routing package loading is unsupported by the current path. The UI should state that gzip decompression requires iOS 16.4+ Safari, rather than only saying that the browser does not support gzip.
- Runtime feature detection remains authoritative. Do not rely only on the User-Agent string.
- Test the actual Safari tab and home-screen-installed app separately.

Physical-device compatibility status: **未計測**. Do not describe iOS 16.4 as a fully verified minimum OS for all app features until the device matrix in `docs/DEVICE_MEASUREMENT.md` has results.
