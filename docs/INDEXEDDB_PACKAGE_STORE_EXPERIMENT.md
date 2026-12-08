# IndexedDB staging, resumable transfers, and cleanup (experimental)

This module remains isolated from the PWA, Service Worker, production package, and PR #2. It uses the experiment database `iphone-navi-offline-experiment`. The database schema is version 3.

## Persistent data model
- `regionMeta`: one active-generation pointer per region.
- `packageGenerations`: immutable generation identity, package version, staging/active/retired state, creation time, and last-touch time.
- `packageFiles`: completed package members keyed by `(region, generation, fileKey)`.
- `regionLocks`: a per-region expiring update lease.
- `downloadStates`: resumable transfer offset, strong ETag, expected size, and manifest SHA-256.
- `downloadChunks`: independently committed byte chunks keyed by `(region, generation, fileKey, offset)`.

## Staging and commit
- New package members are downloaded into an isolated generation; the previous active generation remains readable.
- Every completed file is validated by exact byte size and SHA-256.
- A complete, already-staged member is re-verified and reused after a failed attempt rather than downloaded again.
- The active pointer changes only inside one IndexedDB readwrite transaction that checks the old pointer, live lease, and staging generation.
- A per-region lease is acquired before downloads. A second tab is rejected with `REGION_BUSY` before its downloader starts.
- Each transfer chunk renews the lease and atomically advances its persisted byte offset.
- Quota, network, abort, integrity, stale-generation, and transaction errors do not switch the active pointer.

## HTTP Range resume contract
`experiments/offline-cache/http-range-resume.js` exposes `createResumableFetcher({fetch, repository, crypto})`.

A partial file is resumed only when all of these conditions hold:
1. The persisted transfer has a valid strong ETag (weak `W/` ETags are not accepted).
2. The next request includes `Range: bytes=<offset>-` and `If-Range: <same ETag>`.
3. The response is `206`, its `Content-Range` starts at the persisted offset, and its total equals the manifest size.
4. The response ETag exactly matches the saved ETag.
5. The response is identity encoded and the actual streamed byte count matches the declared range length.
6. The completed file passes the manifest size and SHA-256 checks.

Safe fallback rules:
- A `200` response to a ranged request replaces the partial data; it is never appended.
- `416`, an invalid `Content-Range`, a changed/weak ETag, or an encoded range response clears the old partial and retries as a fresh full GET.
- A failure while reading the body leaves only fully checkpointed chunks and their offset in IndexedDB.
- After the complete member is durably written to `packageFiles`, its transfer chunks are cleared. If the app stops in the narrow interval before cleanup, the next attempt verifies and reuses the completed staged member, then clears the leftover transfer.
- Resume requires retrying with the same region, generation ID, file key, expected size, and SHA-256. A new generation is a new transfer identity.

Servers must support byte ranges, permit the `If-Range` request header in CORS preflight (`Access-Control-Allow-Headers`), and expose `ETag`, `Content-Range`, and `Content-Encoding` to the browser where applicable (`Access-Control-Expose-Headers`). If these headers are unavailable, the fetcher safely falls back to a full download. For non-resumable full bodies, the fetcher renews the update lease at each received stream chunk; a long idle period before the next chunk can still let the lease expire, which is why real network-timeout testing remains required. Range responses with non-identity content encoding are not combined.

## Abandoned staging cleanup
`cleanupAbandonedStaging({olderThanMs, limit})` defaults to generations untouched for 24 hours and at most 100 removals per call.

Cleanup runs in one readwrite transaction spanning region pointers, locks, generation metadata, completed files, transfer state, and transfer chunks. It deletes only records still marked `staging`, older than the cutoff, not pointed to by the active region metadata, and not protected by a live lease for that generation. This transaction conflicts/serializes with lease acquisition and chunk writes, preventing cleanup from racing an active transfer.

Retired generations are deliberately not removed by this method. A separate retention policy must be designed and tested before old active packages are reclaimed.

## Failure simulation
Node tests cover:
- network interruption after persisted chunks, then resume from the exact byte offset;
- 200 instead of 206, changed ETag, 416, malformed Content-Range, weak ETag, and compressed range fallback;
- quota/write/commit failure, partial staging, same-generation retry, and completed-file reuse;
- one-member corruption repair, missing member repair, two-tab lease conflict, and stale lease takeover;
- expired staging cleanup, preservation of active generations, and skipping generations with live leases.

The test double exercises the state machine and injected transactions. It is not an actual Safari IndexedDB implementation.

## Explicit limitations and release gates
- Not wired into the PWA downloader, PMTiles loader, routing graph, catalog, or Service Worker.
- No actual iPhone test has proved app termination recovery, Safari eviction behavior, reboot durability, or free-space behavior.
- A complete file is currently assembled and SHA-256 checked through Web Crypto; large-file peak memory use must be measured on the target iPhone before integration.
- Browser fetch may hide ETag or content-encoding headers for cross-origin responses unless the server exposes them. In that case resumable mode will not be used.
- Real-device checks remain required: interrupted transfer, Safari force-quit, cold reopen offline, iOS restart, quota pressure, two open tabs, and damaged single-file repair.
- No production integration, release, PR merge, or Pages deployment is permitted before these gates pass.
