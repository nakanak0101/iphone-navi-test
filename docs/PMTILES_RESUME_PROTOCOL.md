# PMTiles resumable-download protocol (experiment only)

Status: proposal and test contract. Existing downloader does not yet resume from the last committed chunk; failed transfers are cleaned and restarted from byte zero.

## Stage record
- Unique generation key, isolated from currently installed package key.
- Package/catalog version, expected total bytes, chunk size and per-chunk SHA-256 list.
- Per-chunk committed bitmap; a chunk is committed only when bytes hash correctly and the IndexedDB transaction containing the chunk and marker completes.
- HTTP ETag or Last-Modified validator from the initial response, plus creation/update times and state (downloading, verified, invalid).

## Resume algorithm
1. Request only the first contiguous missing chunk range.
2. Require HTTP 206, exact Content-Range start/end/total and a matching If-Range validator. HTTP 200, changed ETag, changed total or wrong range invalidates the stage; never append ambiguous bytes.
3. Hash each complete chunk against catalog SHA-256 before saving; commit bytes+marker atomically.
4. On abrupt process exit, discard incomplete in-memory tail; keep only fully committed chunks if stage metadata is valid.
5. Re-read and re-hash all claimed committed chunks before resuming. Do not trust the marker alone.
6. After all chunks arrive, validate whole-file hash where feasible and parse PMTiles header through the custom range source; only then atomically publish the new manifest. Retain old installed generation until publication succeeds.
7. Explicit cancellation deletes stage. Unexpected termination may preserve an age-bounded recoverable stage; malformed/orphaned/expired stages are cleaned on startup.

## Fail-closed rules
- If byte ranges or validators are unsupported, restart as a clean streaming download; do not combine generations.
- Quota failure deletes incomplete stage and stops retrying automatically.
- Missing/corrupt persisted chunk invalidates its stage; default safe recovery is restart from zero.
- Unknown/malformed metadata is not resumable.

## Tests required
- Restart after chunks 0 and 1 committed resumes at exactly 2*chunkBytes.
- Wrong Content-Range, validator mismatch, HTTP 200 instead of 206, altered total size all invalidate stage.
- Process death during a chunk commits no partial chunk.
- Persisted chunk tampering is detected by rehash.
- Concurrent downloads use separate generation keys.
- Quota error leaves existing installed generation intact.
- Manifest switch follows complete PMTiles validation only.
- Legacy Blob-backed installations remain readable.

Actual iPhone Safari IndexedDB, quota, eviction, termination and production-host Range behavior still require physical-device testing.
