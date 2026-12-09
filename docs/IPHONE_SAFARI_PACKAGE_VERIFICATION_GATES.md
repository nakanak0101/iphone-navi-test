# iPhone offline package verification gates

This plan stays isolated on `experiment/offline-cache-recovery-20261208`.
It does not change production startup, publish Pages, deploy, or merge PR #2.

## Test order and stop conditions

1. Keep the existing 38 recovery/Range/atomic-switch tests green.
2. Run deterministic large-payload tests at 1, 4, and 8 MiB per member. Report bytes written, largest single member, SHA-256 result, and typed quota/abort outcomes.
3. Add a Blob-based storage experiment only behind an explicit option. Compare peak JS allocation proxies and duplicate byte copies against the current ArrayBuffer path. Do not replace the current path until measurements on target iPhones show a repeatable improvement and all integrity/recovery tests pass.
4. Use the already verified Chiba PMTiles artifact for a read-only parser/range validation test. Verify the header, root directory reads, tile lookup ranges, and archive digest. Never modify the artifact or production PMTiles loader during this stage.
5. Only after CI is stable, perform Safari hardware testing on iPhone XR and a newer iPhone: installation size, IndexedDB quota estimate, storage persistence request, staged download, background/force quit, cold reopen in airplane mode, PMTiles local range reads, and quota recovery.
6. GPS, compass heading, and track recording remain a separate real-device gate. Simulator/unit tests must not be described as proof of iOS permission, sensor accuracy, or lifecycle behavior.

## Evidence labels

- CI simulation: Node.js + fake IndexedDB. Validates algorithm contracts, not WebKit implementation or real storage limits.
- Artifact inspection: checks exact Chiba archive bytes on CI, not Safari rendering.
- Device verified: only when an iPhone model, iOS version, Safari version, result and reproducible steps are recorded.

## No-regression policy

- Stop and fix the new test harness if existing tests fail.
- Do not change `indexeddb-package-store.js`, the production PWA, or PR #2 to accommodate a faulty test fixture.
- Make changes in one grouped commit and run the complete offline-cache suite once.
- Never treat quota estimate as reserved capacity; handle actual QuotaExceededError and preserve the prior active generation.
