# Installed regional asset integrity status (PR-E)

Status: isolated additive update to the Run #169 PR-D test candidate. No release/deploy.

## Before / After
- Before: NaviDataManager.installed(region) returned the manifest record when present. Settings inferred “保存済み” from that manifest alone, without checking whether the referenced Blob, metadata or PMTiles chunks still existed. A manifest could therefore outlive evicted/missing stored assets.
- After: inspectInstalled(region) distinguishes missing, partial and complete. It reads the existing manifest, validates the asset-key map, uses IndexedDB getKey() to confirm each normal Blob and each PMTiles chunk key exists without materializing large payloads, and checks lightweight metadata plus the small PMTiles chunk index. The installed() API returns a manifest only when all referenced files pass the preflight, preventing auto-load of an incomplete routing graph. The app checks inspectInstalled() explicitly at startup and retry: complete loads the routing graph; partial enters Safe Mode and still attempts to load the independent PMTiles basemap; missing preserves the first-run demo behavior.

## Existing IndexedDB compatibility
- DB name, DB version, object-store name, manifest key format, per-file keys, metadata keys and PMTiles chunk key format are unchanged.
- Inspection is read-only: no put/delete/clear calls are issued.
- Older normal Blob metadata without a recorded byte count remains accepted when Blob and region/version/name metadata exist. Newly downloaded normal blobs record expected bytes and source SHA-256 in their existing metadata record; no DB schema migration is required.
- PMTiles uses the existing chunk record and chunk keys. Inspection checks the index, total bytes, chunk size/count, stored bytes, chunk-hash list length and each chunk key's presence using getKey(). It deliberately does not fetch chunk payloads to inspect their byte lengths or recompute their SHA-256 during Settings open. Download-time verification and the PMTiles reader's on-demand SHA-256 checks remain responsible for payload integrity.

## UI behavior
- Initial text changes to “地域データの保存状態を確認中…”.
- Settings open, region selection change, app startup, download completion and delete completion refresh the full inspection.
- Complete: “千葉県 保存済み · N/Nファイル確認 · version”.
- Partial: “千葉県 一部のみ保存（N/Nファイル確認）· 再ダウンロードが必要”.
- Missing: “千葉県 は未保存です”.
- If a download is in progress, status refresh does not overwrite its progress UI. A monotonically increasing revision prevents a slower previous-region inspection from overwriting a newer selection.

## Tests
- tests/test_installed_asset_integrity_patch.py: patch contracts, fail-closed anchors and idempotency.
- tests/installed-asset-integrity.test.js: read-only IndexedDB mock with complete, missing Blob, missing PMTiles chunk, wrong Blob size and missing manifest cases.
- PR-D GPS follow/locate tests are re-run against the changed app.
- JavaScript syntax, BUILD_ID regeneration, build-info generation, tree verification and final extracted-ZIP verification.

## Not verified
Real iPhone IndexedDB quota eviction, actual 296 MB saved records on the user's device, Safari transaction timing under memory pressure, and real-world persistence/eviction behavior remain device checks. The VM test uses a deterministic IndexedDB mock and does not prove native iOS storage guarantees.

No IndexedDB records are deleted or migrated by the inspection itself. SchemaVersion 3 JSON.gz, Safe Mode, MapLibre/PMTiles, routing policy, and normal route behavior are unchanged. No Pages/Firebase deploy.
