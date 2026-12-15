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
- PMTiles verification uses bounded chunk ArrayBuffers and rejects bad/missing chunk metadata; note that the current implementation still retains the received Blob before chunk verification.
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

## Current build-blocker note

The integrated run `49499225437` completed with failure because the runner could not connect to `download.geofabrik.de:443`. The OSM/PMTiles setup and all pre-build tests succeeded; no Chiba data files or build report were generated. This was an external source connectivity failure, not a memory or disk exhaustion event.
