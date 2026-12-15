# PMTiles transfer memory boundary

Status: inspection contract, not a downloader rewrite.

## What the current candidate does

The candidate's PMTiles SHA verifier calls `blob.slice(start, end).arrayBuffer()` for bounded chunks. That limits each digest input buffer to the configured chunk size (currently 4 MiB in the generated package metadata).

However, bounded hash buffers do **not** prove end-to-end streaming. The download path first produces a complete Blob / Blob assembled from response chunks and retains that Blob while the later chunk verifier reads slices. Therefore the current implementation still retains the full PMTiles response Blob during verification.

## What this contract checks

`tests/pmtiles-transfer-boundary.test.js` reads the actual data-manager source and verifies:
- chunk verification exists and hashes bounded Blob slices;
- the existing code still buffers a response as Blob;
- it does not claim a proven direct stream-to-IndexedDB staging path.

This is deliberately a guard against overstating memory improvements. It does not estimate WebKit process memory or claim that a single 4 MiB ArrayBuffer is the total browser footprint.

## Next implementation gate

A future real streaming implementation must:
1. Read `Response.body` incrementally with an abort-aware reader.
2. Persist each received range/chunk into a staging store without first concatenating the entire response into one Blob.
3. Persist transfer metadata (expected asset version, total bytes, chunk index/range, and integrity metadata) so a cancelled or terminated transfer cannot be mistaken for an installed asset.
4. Validate each chunk before it becomes eligible for finalization; validate the complete asset hash if the manifest requires it.
5. Atomically promote a fully verified staged asset to the installed key, then publish the installed-region marker.
6. On startup, discard or resume incomplete staging data only when its URL/version/size/hash metadata still matches the current catalog.
7. Add crash/interruption tests for every boundary: before write, after chunk write, after final chunk, during verification, during promotion, and before installed-state publication.

Do not change schemaVersion 3 routing, catalog keys, or installed-asset semantics until this contract has an implementation and regression coverage. A two-Blob staging scheme may temporarily require additional disk quota; account for that during preflight.
