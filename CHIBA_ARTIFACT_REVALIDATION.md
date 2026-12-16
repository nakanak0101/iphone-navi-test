# Chiba offline artifact revalidation

Status: checklist. A package is not accepted merely because the workflow artifact uploaded.

## Provenance gate

- Record workflow run ID, final conclusion, head commit SHA, PR number, artifact ID, artifact name, and artifact digest.
- Require workflow conclusion `success` and a non-expired artifact.
- Download the exact artifact from that run. Never substitute a previous run's ZIP.
- Check ZIP CRC/central directory integrity before extraction.
- Read `data/build-info.json`; require schemaVersion 1 and exact source commit / run ID provenance.
- Verify every `runtimeJs` entry's byte length and SHA-256 against the extracted file. Reject missing, extra, or mismatched JS files.
- Verify the catalog and build report agree on PMTiles file name, byte count, full SHA-256, chunk size, and all chunk hashes.
- For each PMTiles chunk, verify SHA-256 and exact expected length (full chunks except the final remainder).
- Verify JSON gzip assets can be decompressed and their decompressed JSON has `schemaVersion: 3`.
- Confirm the production catalog does not point to the CSR/NAVICSR1 experimental output.
- Confirm file and directory permissions in extracted static package allow ordinary web reads; no static files left mode 0600.
- Record total extracted bytes, ZIP bytes, largest individual asset, compressed/decompressed routing sizes, and mobile-payload report values.

## Required safety assertions

- Legacy schemaVersion 3 paths and field names remain readable.
- CSR remains a separate experimental artifact, not substituted into the app catalog.
- Safe Mode marker clears only after graph activation succeeds.
- On previous interrupted-load marker, app boot does not automatically start another graph load.
- A manual retry must first verify that the regional package is installed.
- PMTiles installation reads `Response.body` incrementally, verifies each catalog-defined chunk, and stages verified chunks in IndexedDB before publishing the installed-region manifest. Range reads use the custom PMTiles source; legacy Blob-backed installs remain readable.
- OSM accounting primary categories sum exactly to the source PBF-wide relation count. Scope labels are explicit; unsupported counters are not claimed to be Chiba-only.

## Expected evidence bundle

- Original workflow run and artifact metadata JSON.
- ZIP integrity result.
- build-info.json and runtime JS hash comparison report.
- PMTiles catalog/build-report hash reconciliation.
- schemaVersion 3 gzip validation result.
- mobile-payload-report.json.
- OSM restriction accounting metadata.
- Static asset permissions and package inventory.
- Device test record from docs/IPHONE_SAFARI_FIELD_TEST_2026-12-15.md.

## External source availability and fallback

The build workflow probes Geofabrik before starting the large Kanto PBF transfer. Any non-zero preflight result now skips that transfer and uses the last verified Chiba package only for runtime/PMTiles validation. A transfer-time failure is eligible for the same fallback only when the log identifies a Geofabrik URL-resolution or network/HTTP transfer failure; unrelated build, parser, validation, or disk errors remain hard failures.

When this fallback is used, the package is **not** a fresh OSM build. The build report must record `dataSnapshot.mode = "reused-verified-build-artifact"`, the source workflow run, `sourcePbfDate = "2026-12-14"`, and `freshSourceBuild = false`. For the currently pinned fixture, the source is workflow run `49574384831`. Such a package is useful to validate the current runtime and PMTiles integration, but must never be described as containing newly fetched OSM data.
