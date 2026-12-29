# Installed asset detailed inspection and Safe Mode repair action (PR-E2)

Status: Draft test candidate. No deployment.

## 1. Saved-state wording and invalid result handling

Before: Settings displayed a file-confirmation phrase even though the normal inspectInstalled() pass only confirmed IndexedDB keys and metadata.

After: the normal Settings status says “N/N件の保存記録を確認”. This deliberately describes a storage-record preflight, not a byte-for-byte payload check. A null, non-object, unknown status, invalid counters or inconsistent complete/partial/missing result is rendered as “保存状態を確認できません（内部エラー）”; internal exceptions are not copied to the UI.

## 2. User-invoked detailed size inspection

The “保存データを詳しく検査” control is an explicit user action. It does not run during startup or when Settings opens.

- Files are processed sequentially, one at a time. For each ordinary Blob, IndexedDB store.get(key) is used only after the user starts the detailed inspection; the app reads Blob.size and does not call arrayBuffer(), text() or decompress the contents.
- The expected size is meta.bytes when it is a valid safe integer. For legacy metadata without a byte count, catalog.regions[region].files[].bytes is used only when catalog version equals the installed manifest version. A different catalog version is not used as a size reference; the file is reported as unverifiable instead of creating a false mismatch.
- PMTiles chunk payloads are not fetched. The small PMTiles index record is checked against its own byte/chunk totals and the same-version catalog size. Existing preflight already checks every chunk key exists.
- Progress is shown as item count and file name only. The user can cancel; cancellation aborts the active IndexedDB readonly transaction where supported and stops before the next file.
- The result reports matching sizes, mismatches, or items for which no safe comparison size is available. It never prints coordinates, addresses, search terms, destinations, routes or POI data.
- The get() path is not the lightweight automatic preflight. It can temporarily materialize one stored Blob object in Safari, so the user explicitly opts in and the UI displays progress/cancel.

## 3. Partial-storage Safe Mode action

Before: the Safe Mode primary button was “道路データを再試行”. On partial storage this repeated the same complete/partial check and could not repair the missing asset.

After: a partial-storage Safe Mode shows “設定を開く” as the primary action and hides the repeat-retry button. The settings dialog lets the user inspect the saved state and choose a fresh download. Non-storage startup failures keep their existing retry behavior.

## 4. Repair-only download design proposal (not implemented)

A later repair PR may download only missing or size-mismatched files when:
1. the installed manifest version equals the current catalog version;
2. the manifest asset-key map is valid and the expected catalog key/name/size/hash tuple is unambiguous;
3. every existing file is retained until the replacement is downloaded and validated;
4. replacements are staged under temporary keys, each Blob size and SHA-256 is checked against the catalog, and PMTiles chunks use the existing per-chunk verification;
5. the new manifest is atomically committed only after every required asset is present and verified; otherwise temporary keys are removed and the old manifest remains active;
6. quota preflight covers the temporary duplication peak, and cancellation/termination cannot expose a mixed-version manifest.

Risks: temporary duplicate storage may exceed iPhone quota; deleting old assets before the replacement is committed can destroy the last working map; partial downloads can leave orphaned temporary keys; stale catalogs can mix versions; and PMTiles chunk sets must never be combined across versions. For these reasons this PR does not implement selective repair and leaves “再ダウンロード” as a full-package path.

## Tests

- tests/test_installed_asset_integrity_patch.py: source contracts and idempotency for the inspection API, UI wording, generic invalid-result error, partial Safe Mode Settings action and new controls.
- tests/installed-asset-integrity.test.js: legacy metadata with catalog-byte fallback, size mismatch for a truncated Blob, same-version catalog matching, stale-version “unverifiable” handling, sequential Blob reads (maximum one active Blob-reading transaction), PMTiles index-only check and cancellation between files.
- Existing PR-C / PR-D GPS and MapLibre Safe Mode regressions are rerun.
- Runtime JavaScript syntax, BUILD_ID/build-info generation, final tree verification, ZIP CRC and fresh-extraction verification run in CI.

## Not verified

Actual iPhone Safari behavior when store.get() returns a large Blob, memory peaks during this user-invoked operation, native IndexedDB transaction abort timing, the user's existing saved data and physical-device Safe Mode button behavior are not claimed as verified. VM tests use a deterministic IndexedDB mock.

SchemaVersion 3 JSON.gz, existing IndexedDB DB/version/key formats, Safe Mode, MapLibre/PMTiles, routing policy and normal route behavior are unchanged. No Pages/Firebase deploy.
