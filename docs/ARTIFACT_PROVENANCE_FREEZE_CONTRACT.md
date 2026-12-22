# Run #169 source vs derived artifact verification

This verification is required for every candidate build.

1. Download the exact immutable source artifact and record source run id, artifact id, ZIP SHA-256 and entry inventory.
2. Before overlays, extract build-info.json and runtime JS and compare each recorded byte count/SHA-256 against the exact source bytes. Record any baseline mismatch; do not silently repair it and call the original valid.
3. Apply each patch to a disposable working copy. Save a patch manifest with source path, patcher commit, before/after byte counts and SHA-256 for every touched file.
4. Apply every patch a second time and require byte identity.
5. Generate deterministic BUILD_ID from the final shipped runtime assets, sorted by relative path and hashed with path separators. Exclude timestamps and ZIP metadata.
6. Embed BUILD_ID in runtime identity and Service Worker cache name. Keep cache-first semantics; delete only older cache names within this app namespace on activation.
7. Run node --check for changed JavaScript, all regression tests and verify_build_info.py after the final mutation.
8. Freeze the tree. No JS/SW/runtime edits after final verification. ZIP only the frozen tree.
9. Extract the ZIP and rerun verification, BUILD_ID/cache pairing, catalog and PMTiles chunk hashes, package inventory and archive integrity.
10. Report artifact id, ZIP/app.js/sw.js SHA-256, BUILD_ID, source run, patch commits and tests.

A test candidate is not a release. iPhone Safari SW update, cache deletion, GPS visibility, background lifecycle and memory pressure remain physical-device tests.