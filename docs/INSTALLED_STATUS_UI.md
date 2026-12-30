# Installed status UI follow-up (PR-E2, first tranche)

## Before / After
- Before: the Settings status said “4/4ファイル確認”, although the normal-asset preflight uses IndexedDB key presence and metadata only. It does not read the contents of the large Blob payload.
- After: complete/partial statuses say “件の保存記録を確認”. This wording explicitly describes the check that was actually performed and does not imply a content-level integrity scan.
- A null, malformed or internally inconsistent inspectInstalled() result is reported as “保存状態を確認できません（内部エラー）”. Raw TypeError/exception text is not exposed in the status UI.
- Safe Mode caused by partial regional storage changes the primary action from “道路データを再試行” to “設定を開く”. The Settings dialog is opened directly, rather than repeating the same unchanged partial-data inspection. A normal interrupted graph-load Safe Mode retains “道路データを再試行”. Clearing Safe Mode restores the retry action.

## Repair design (proposal only; not implemented here)
For a future partial-file repair operation:
1. Read the saved manifest and current catalog without deleting the existing generation.
2. Require the saved manifest version to match the current catalog version and validate the complete asset-key map.
3. Compare each expected file's key and lightweight metadata; classify only the missing/mismatched assets as repair candidates.
4. Download candidate assets into temporary generation-scoped keys, validate byte count and SHA-256 (and PMTiles chunk hashes), then atomically switch the manifest only after every selected asset is verified.
5. Keep the current partial generation until the new manifest is committed; clean up orphan temporary keys only after commit.
6. If the version differs, manifest structure is invalid, or the catalog is unavailable, fall back to the existing full download path.

Risks: the current DataManager download path writes the region manifest after a complete package; reusing it for partial repair without generation-scoped keys may overwrite good records early or mix two versions. Concurrent downloads/removals and Safari quota pressure must be handled. The proposed repair should be a separate PR after device validation.

## Tests
- tests/test_installed_status_ui_patch.py: exact source anchors, truthful wording, invalid-shape handling, partial Safe Mode action, restoration to retry action, idempotency and fail-closed partial-patch handling.
- Existing PR-E DataManager tests are rerun unchanged.
- Runtime JS syntax and final package BUILD_ID/build-info/ZIP verification are rerun in CI.

## Not verified
No user-triggered Blob size scan or partial-file repair is implemented. Existing normal Blob payloads are not materialized by this PR. Actual iPhone Safari Settings dialog behavior and visual Safe Mode action are device-only checks.

SchemaVersion 3 JSON.gz, IndexedDB DB/version/key formats, Safe Mode map-only PMTiles fallback, MapLibre and existing routing behavior are preserved. Draft only; no deployment.