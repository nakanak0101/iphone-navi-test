# N4 cumulative iPhone device-test candidate

## Source and included Draft work
- Source package: verified Run #169 map-first viewport artifact from workflow run 52740415122.
- The build-info includedPrs and integrationBranch fields, plus TEST_CANDIDATE_NOT_RELEASE.txt, carry the exact included PR head commits.
- Included work: #78 installed-asset integrity, #79 manual decompression lab, #81 GPS state-machine contracts, #82 pre-cache-complete BUILD_ID/final-ZIP/deploy guard, #83 installed-status UI, #84 MapLibre init serialization, #85 Safe Mode camera follow, #86 map-first layout, #87 startup init order, #88 observed-permission GPS policy, #89 diagnostics wrap.
- PR #81's state-machine implementation already exists in the Run #169 candidate; N4 runs its regression tests and does not blindly reapply a second copy of the implementation.

## Build order
1. Extract the PR #86 verified package.
2. Apply #78 data-manager/IndexedDB inspection, then #83 status UI.
3. Verify #81 state-machine contracts.
4. Apply #87 startup-order, #88 observed permission, and #89 diagnostics-wrap changes.
5. Apply #79 decompression-checkpoint summary and add the standalone manual lab page at /decompress-memory-lab.html. It is not linked from index.html and is never auto-run.
6. Regenerate BUILD_ID from all SHELL and REQUIRED_RUNTIME files, including vendor/maplibre-gl.css; regenerate and verify build-info against the final extracted ZIP.
7. Write and verify includedPrs, integrationBranch, source Artifact run ID, derivedCandidate=true, and the deploy-rejection marker.

## Test gates
- IndexedDB integrity: complete/partial/missing, PMTiles chunk keys, no Blob payload materialization, no writes/deletes.
- Installed UI: truthful “保存記録” wording, partial Safe Mode opens Settings, refresh on launch/settings/download/delete.
- GPS: state-machine, N1 startup environment matrix, N2 permission authority/mismatch/retry/ring buffer, N3 diagnostics wrapping.
- Navigation regressions: camera follow/pause/locate, MapLibre init races and diagnostics, existing route/search and storage contracts.
- Memory lab: synthetic E1-E5 gzip fixture, 32 MiB checkpoint, BUILD_ID binding, no IndexedDB use/content display.
- Packaging: BUILD_ID and runtimeJs inventory, every SHELL/REQUIRED_RUNTIME asset, catalog/file/chunk hashes, permissions, ZIP CRC and fresh extraction.
- Deploy guard: intentionally rejects this candidate because derivedCandidate=true and marker exists. No deployment is run.

## Important boundaries
- SchemaVersion 3 gzip JSON remains canonical. No CSR default switch, routing format migration, map architecture change, or road policy change.
- The manual lab is optional, standalone and default-off. It fetches the regional routing gzip with cache:no-store, reads no IndexedDB and does not print route records or coordinates.
- No iPhone physical test is claimed by CI. Real iPhone Safari must verify GPS, installed status, camera behavior, and E1-E5 memory/termination.
- This branch is disposable test integration only. Keep Draft; do not merge, publish GitHub Pages or deploy Firebase.


## Build provenance semantics (L2)
- `githubSha` is the exact commit checked out by the workflow that built the package.
- For a push event, `prHeadSha` and `baseSha` are null. They are populated only for a real pull_request event.
- `integrationHead` identifies the N4 cumulative integration baseline; `sourceCommit` identifies the source PR #86 package commit; `parentArtifactRunId` identifies the workflow run that produced the source ZIP.
- `sourceArtifactRunId` remains as a compatibility alias of `parentArtifactRunId`.
- Field definitions and verification rules are in `docs/BUILD_INFO_FIELDS.md`.
