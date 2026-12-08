# Offline map cache integrity and recovery contract

Experimental only. No production app, Service Worker, release bundle, deployment, or PR #2 integration.

## Goals
1. Install a complete new shell before activation; never delete the previous working shell during install.
2. Download a region into a staging generation; validate byte size and SHA-256 before publishing it.
3. Abortions, quota errors, and failed writes leave the active generation unchanged.
4. Verify each stored member independently and repair only damaged members.
5. Serialize operations per region and reject stale generation commits.

## State model
Region states: absent -> downloading -> validating -> ready. Exceptions or aborts leave a failed/degraded state; a previous committed generation remains usable.
Download completion alone must never set a region to ready.

Every immutable generation records region ID, package version, schema version, file key/path, byte size, SHA-256, generation ID, and verification status.
The active-generation pointer changes only in one IndexedDB readwrite transaction after every staged file is validated.

## Staging and commit
- Download each file with AbortSignal support.
- Stage under (regionId, generationId, fileKey), never overwrite active bytes in place.
- Reject failed HTTP status, byte-size mismatch, hash mismatch, opaque responses, and malformed manifests.
- Recheck quota before writes; handle QuotaExceededError without changing the active pointer.
- Atomically commit metadata and active pointer after the complete set validates.
- Clean abandoned staging generations only after a successful commit.
- Without range/ETag proof, restart an incomplete file rather than concatenating an untrusted partial response.

## Recovery
- Verify existence, size, and SHA-256 of each file in the active manifest.
- Produce a damage list containing only missing or corrupt file keys.
- Download damaged members into a new generation; copy verified members into staging.
- Commit only after every member validates.
- If repair fails, preserve the previous generation and mark the region degraded.
- Diagnostic reports stay on-device; no upload path.

## Cache policy
- Cache Storage is for app shell/runtime assets only.
- Regional PMTiles/routing payloads are stored via the region package store and bypass Cache Storage.
- New shell must install completely before activation.
- Avoid unconditional skipWaiting while old clients are active unless a compatible migration strategy is verified.
- Delete old app-owned shell caches only after successful install/activation; never delete unrelated caches.
- App build ID, shell assets, and catalog schema must be version-consistent.

## Required tests
- interrupted fetch at start/mid-body, abort and network error
- quota error during staging write
- digest mismatch, truncated size, missing record
- failed commit does not switch active pointer
- successful commit updates pointer exactly once
- repair downloads only invalid keys
- concurrent/stale generation rejection
- old version remains usable while a new version installs or fails
- failed shell install does not activate or remove old shell
- offline reopen after upgrade

## Device gate
Node mocks/fake IndexedDB are contract tests, not Safari durability proof. Target iPhone Safari/PWA tests are required: airplane-mode cold start, close/reopen, OS restart, interrupted download, low-space failure, update with old tab open, and repair of one corrupted file. No production integration before all gates pass.