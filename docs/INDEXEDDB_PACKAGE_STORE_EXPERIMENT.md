# IndexedDB staging and atomic package generations (experimental)

This module remains isolated from the PWA, Service Worker, production package and PR #2. Its database name is `iphone-navi-offline-experiment`; records are keyed by `(region, generation, fileKey)`.

## Implemented contract
- Each update downloads to an isolated generation; the prior active generation remains readable.
- Every member is checked by byte length and SHA-256 before publishing.
- A short IndexedDB readwrite transaction compares the previous active generation, validates the current region lease, and changes the active pointer atomically.
- A per-region lease record is acquired in a readwrite transaction before downloads. A second tab receives `REGION_BUSY` before its downloader runs.
- Lease ownership and expiry are checked before each staged write and again in the final commit.
- Quota, fetch, abort, integrity, stale-generation and transaction errors do not switch the active pointer.
- Repair copies verified members and calls the downloader only for missing or corrupt members.
- Cleanup refuses active generations and generations protected by a live lease.

## Failure simulation
The dedicated Node suite simulates network loss after a partial write, AbortSignal cancellation, QuotaExceededError, commit abort, one-file corruption, missing records, stale generation and a concurrent second tab. A failed or interrupted attempt intentionally leaves staging records for explicit cleanup; active data remains unchanged.

## Explicit limitations
- Test double exercises the state machine and injected transaction failures; it cannot reproduce iOS termination, Safari eviction, filesystem pressure, or actual IndexedDB durability.
- We cannot programmatically close Safari itself from CI. A browser tab/OS kill test must be run on a physical iPhone.
- It is not yet connected to the actual PWA package downloader, PMTiles, routing data loader, catalog or Service Worker.
- No resumable HTTP range support. Unless Range and ETag/If-Range are validated against the package manifest, a partially received file must be downloaded again.
- No automatic deletion of interrupted generations. Cleanup is an explicit operation; production cleanup should be age-based and re-check locks atomically in one transaction.
- iOS Safari cold start, offline relaunch, device reboot, storage eviction and app update remain real-device gates.
