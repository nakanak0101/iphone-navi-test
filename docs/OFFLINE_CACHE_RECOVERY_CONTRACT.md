# Offline map cache integrity and recovery contract

Experimental only. No production app, Service Worker, release bundle, deployment, or PR #2 integration.

## Goals
1. Install a complete new shell before activation; never delete the previous working shell during install.
2. Download a region into an isolated generation; validate byte size and SHA-256 before publishing it.
3. Aborts, quota errors, and failed writes leave the active generation unchanged.
4. Verify each stored member independently and repair only damaged members.
5. Serialize operations per region and reject stale generation commits.
6. Resume a partially received file only with a strong ETag and exact HTTP Range proof.
7. Remove only expired, inactive, unleased staging generations.

## Persistent state
Database schema v3 adds:
- `packageGenerations` for staging/active/retired state and creation/last-touch timestamps.
- `downloadStates` for a transfer's persisted byte offset, strong ETag, expected size, and SHA-256.
- `downloadChunks` for independently committed byte ranges.

A transfer identity is the tuple `(region, generation, fileKey)`. A retry must retain the same generation ID and manifest identity to resume. A completed staged file is re-verified and reused even if the client failed before committing the package pointer.

## Range and ETag rules
- Resume requests use `Range: bytes=<offset>-` and `If-Range: <saved strong ETag>`.
- Append only a `206` response with matching strong ETag, exact Content-Range start and total size, identity encoding, and matching actual body length.
- Never append a `200` response. Replace all partial chunks and treat it as a fresh full body.
- On `416`, changed/weak ETag, invalid Content-Range, or encoded range response, clear the partial transfer and retry a full GET.
- Check final file size and SHA-256 before it can enter the completed package store.
- If the server/CORS setup does not expose a strong ETag or support ranges, use full-file download.

## Atomic staging and commit
- Download each member under `(regionId, generationId, fileKey)`; never overwrite active bytes in place.
- Stage metadata is created with a lease in one transaction. Each partial chunk advances transfer state and renews the lease in a single transaction.
- Reject non-success HTTP status, wrong byte size, hash mismatch, opaque responses, malformed manifests, and stale generation commits.
- Atomically publish the active-generation pointer only after every file validates and the live lease is rechecked.
- A failed or interrupted attempt leaves staging and any complete checkpoints available for retry; it does not publish the new generation.

## Cleanup policy
- Automatic cleanup is limited to staging generations untouched for at least the configured age (default 24 hours), with a maximum batch size.
- Cleanup checks the active pointer and region lease while holding a transaction that also covers generation metadata, completed files, and partial transfer records.
- A staging generation with a live lease or an active pointer is never deleted.
- Retired generations are not cleaned by this routine; old-package retention is a separate policy.

## Repair
- Verify existence, size, and SHA-256 of each file in the active manifest.
- Produce a damage list containing only missing or corrupt file keys.
- Download damaged members into a new generation; copy verified members into staging.
- Commit only after every member validates.
- If repair fails, preserve the previous generation.

## Cache policy
- Cache Storage is for app shell/runtime assets only.
- Regional PMTiles/routing payloads are stored via the region package store and bypass Cache Storage.
- New shell must install completely before activation.
- Avoid unconditional skipWaiting while old clients are active unless a compatible migration strategy is verified.
- Delete old app-owned shell caches only after successful install/activation; never delete unrelated caches.
- App build ID, shell assets, and catalog schema must be version-consistent.

## Required tests
- interrupted fetch at start/mid-body, abort, network error, and same-generation retry
- matching/mismatching ETag, weak ETag, 200, 206, 416, malformed Content-Range, encoded-range fallback
- quota error during staged file or transfer chunk write
- digest mismatch, truncated size, missing record
- failed commit does not switch active pointer
- successful commit updates pointer exactly once
- repair downloads only invalid keys
- concurrent/stale generation rejection
- cleanup skips active and live-leased generations and removes stale partials atomically
- old version remains usable while a new version installs or fails
- failed shell install does not activate or remove old shell

## Device gate
Node mocks/fake IndexedDB are contract tests, not Safari durability proof. Target iPhone Safari/PWA tests are required: airplane-mode cold start, close/reopen, OS restart, interrupted transfer, low-space failure, update with old tab open, and repair of one corrupted file. No production integration before all gates pass.
