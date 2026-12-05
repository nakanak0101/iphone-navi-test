# iPhone NAVI — V1.6.2 integration workspace

This is a validation workspace, not a published release.

- Source baseline: iphone_navi_v1_6.zip (V1.6.1 archive)
- Vehicle barrier routing: applied by tools/apply_routing_barrier_patch.py
- Japanese address/POI regression: tests/address-search-regression.test.js
- GitHub Actions: .github/workflows/validate-v162.yml (validation only; no Pages deploy)

The full integrated ZIP supplied separately was inspected and is available as a local package, but it has not yet been transplanted into this repository because the current repository workflow remains archive-plus-patcher based. This branch therefore avoids claiming the extracted app tree is already the official GitHub source.

Release blockers include missing vendor map runtime, glyph/sprite manifest and files, completed Chiba map/graph/POI/address data, and iPhone Safari field testing. Check INTEGRATION_STATUS.md before interpreting results.

Do not consider this install-ready for offline navigation until all release gates in INTEGRATION_STATUS.md pass.
