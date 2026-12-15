# PMTiles incremental integrity verification design

Status: design specification only. Build-side hashes exist in PR #11; the iPhone download/runtime consumer is not implemented.

## Goal
Verify the local PMTiles file against the build-generated full SHA-256 and 4 MiB chunk hashes without creating a second ~99 MB ArrayBuffer via `blob.arrayBuffer()`.

## Required manifest fields
For each PMTiles asset:
- exact byte length;
- full-file SHA-256;
- chunk size (currently 4 MiB);
- ordered SHA-256 array for each chunk;
- hash algorithm identifier (`SHA-256`);
- schema/version for the integrity record.

The last chunk may be shorter. The expected chunk count must equal `ceil(bytes / chunkBytes)`. Reject missing, extra, reordered, malformed, or wrong-length metadata.

## Download algorithm
1. Fetch the PMTiles asset using the existing regional-download path.
2. Consume the response as a ReadableStream where supported; fall back to bounded Blob slices when possible.
3. Maintain a single chunk buffer no larger than the declared chunk size. Do not accumulate response chunks solely to hash them.
4. For every completed chunk, calculate SHA-256 with Web Crypto, compare to the corresponding manifest hash, then write the verified chunk into a staging record in IndexedDB.
5. Store a per-chunk completion bitmap/hash receipt alongside the staging package. A failed chunk must never be marked complete.
6. After all chunks are persisted, stream the staged chunks in order through an incremental SHA-256 implementation or verify a canonical full-file hash using a proven streaming implementation. Web Crypto `subtle.digest` itself is not streaming; passing one giant concatenated ArrayBuffer would defeat the memory goal.
7. Verify exact byte count and full-file hash before switching the active package manifest pointer.
8. Only after the pointer switch succeeds may the old package be cleaned up, and only after all in-flight readers have released it.

## Safari compatibility
- Feature-detect ReadableStream and required crypto APIs.
- Safari may suspend background tabs or terminate a page during long writes. Persist verified-chunk progress transactionally; on next explicit user retry, resume only chunks whose data and integrity receipt are both present and revalidated.
- Do not promise background completion.
- Keep existing Blob-based behavior as a compatibility fallback only when its memory cost is acceptable; otherwise stop with a clear retry message rather than partially activating a file.
- Respect quota failures and preserve the prior installed generation.

## Test matrix
- Correct full file / correct chunks.
- Corrupted byte in first, middle and last chunk.
- Missing/extra/reordered chunk hashes.
- Truncated last chunk and wrong declared total.
- Network interruption mid-chunk; chunk is not committed.
- Interruption after chunk commit but before manifest update; next run reconciles safely.
- IDB transaction abort/quota error preserves active package.
- Duplicate retry does not double-count bytes.
- Force-quit/relaunch resumes only after explicit user action.
- Old package remains readable during staging and on any verification failure.

## Important API constraint
Web Crypto `crypto.subtle.digest("SHA-256", data)` requires the supplied data buffer; it is not an incremental streaming digest API. Per-chunk SHA verification can therefore remain bounded, but verifying a conventional whole-file SHA without a streaming implementation requires a final full-buffer allocation. Choose and test a reviewed incremental SHA-256 implementation for the full digest, or define the chunk-hash tree as the authoritative integrity record with an explicit versioned format. Do not claim both bounded memory and streaming full-file SHA using a single giant `subtle.digest` call.

## Acceptance gate
Keep the current PMTiles package and MapLibre/PMTiles protocol contract unchanged. The new verifier must pass browser-level tests, be idempotent after interruption, preserve package pointer atomicity, and be tested on iPhone Safari with force-quit/relaunch and low storage before activation is approved.


## 9. Runtime contract fixture status

A test-only fixture may validate the protocol between chunk source, hash verifier and staging writer, but it must not be used as evidence that the shipped `js/data-manager.js` has been integrated. The production integration acceptance test must load the exact patched source file from the extracted application archive, inject a fake fetch/IndexedDB/Web Crypto environment, and assert that no full-size `Blob.arrayBuffer()` or whole-file concatenation is used for the PMTiles verification path.
