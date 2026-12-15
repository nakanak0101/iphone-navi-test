# PMTiles chunked IndexedDB streaming

Status: implementation candidate. Synthetic and source-integration tests are provided; actual iPhone Safari validation remains pending.

## Previous memory boundary

The earlier downloader used \`Response.blob()\` (or accumulated response chunks into one Blob), then hashed bounded Blob slices. That limited each temporary hash input but still retained the complete 98.9 MB PMTiles Blob during verification and storage.

## New implementation candidate

The PMTiles path now uses a separate streaming pipeline:

1. Read \`Response.body\` incrementally with an abort-aware stream reader. PMTiles does not fall through to \`readWithProgress()\` or \`response.blob()\`.
2. Assemble at most one catalog-sized chunk at a time (4 MiB in the current Chiba catalog).
3. Calculate SHA-256 and compare the expected catalog chunk hash before writing that chunk to IndexedDB.
4. Store verified chunks independently under a unique staging key. Store byte count, chunk count, package version, chunk size, creation time and expected hashes in the staging metadata.
5. After every byte and chunk is verified, create a custom PMTiles source and parse the PMTiles header through that source before the install manifest can be committed.
6. Publish the new regional manifest only after all assets are complete. Keep the previous installed generation until the new manifest transaction succeeds.
7. Give the vendored PMTiles library a custom source implementing \`getKey()\` and \`getBytes(offset, length, signal)\`. Each archive request loads only the chunk(s) covering the requested byte range. One most-recent chunk is cached; each loaded chunk is size-checked and SHA-256 verified on first read.
8. Normal startup and map-only Safe Mode use the same custom range source. Existing installations whose PMTiles asset is still a Blob remain readable through a legacy FileSource fallback.
9. Region removal and failed-download cleanup delete PMTiles chunk records as well as metadata. Chunk deletion enumerates actual stored key prefixes instead of trusting a persisted chunkCount; the legacy fallback is bounded to avoid an unbounded deletion loop if metadata is corrupted. Unreferenced staging records older than 24 hours are cleaned before a later download.

This avoids constructing and retaining a single 98.9 MB response Blob. It is not a claim that total WebKit memory is 4 MiB: browser/network buffering, the current write chunk, requested range buffers, MapLibre/PMTiles caches and JavaScript runtime all use additional memory.

## Compatibility and boundaries

- Routing data remains schemaVersion 3 JSON.gz and stays the default.
- CSR/NAVICSR1 remains experimental and default-off; the PWA does not use it.
- Existing Blob-backed PMTiles installs remain readable.
- The install manifest is not switched until the new package has been received, all PMTiles chunk hashes checked, and the PMTiles header parsed.
- The catalog schema, PMTiles v3 format, routing graph and route semantics are unchanged.
- A cancelled or failed transfer is discarded; automatic resume of an interrupted PMTiles HTTP transfer is not implemented in this step.

## Tests

- Synthetic stream tests send uneven response chunks across storage-chunk boundaries and verify exact byte-range reads spanning multiple IndexedDB chunks.
- They reject a corrupted incoming chunk before staging, a short response, an aborted stream, an invalid byte range, missing stored data and a corrupted stored chunk.
- The patcher test verifies idempotence, normal map startup and Safe Mode integration, cleanup, and absence of Blob construction/readWithProgress in the PMTiles download path.
- The standalone guardrail workflow tests against the V1.6.1 source archive with the same existing runtime patchers. The full PR #16 build will also run the custom reader against the generated Chiba PMTiles archive and vendored PMTiles library.

## Additional storage resilience guardrails

- CI includes a synthetic expired-partial-stage test that verifies all associated chunk and metadata keys are pruned while currently installed PMTiles data stays available.
- Missing or tampered stored chunks must fail closed and never return partial range bytes.
- A simulated IndexedDB quota/write failure after the first committed chunk must trigger stage cleanup, leaving no partial stage key, metadata key, or chunk record.
- The test harness injects cleanup dependencies; it is not a substitute for Safari's real IndexedDB transaction, quota, eviction or crash behavior.

## Still required on an iPhone

CI/Node tests do not reproduce iOS Safari IndexedDB, quota eviction, process termination, backgrounding or actual MapLibre rendering. The real-device test must cover initial download, reload, app restart, map pan/zoom and multiple range requests, airplane mode, cancellation during PMTiles download, recovery/cleanup of staging records, installing an update while an old map remains installed, Safe Mode, storage pressure and Safari termination.

Passing source tests is not a claim that iPhone Safari has passed these scenarios.
