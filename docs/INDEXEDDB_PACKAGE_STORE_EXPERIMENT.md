# IndexedDB staging and atomic package generations (experimental)

This module is isolated from the PWA and PR #2. It uses a separate database name, `iphone-navi-offline-experiment`, and immutable keys `(region, generation, fileKey)`.

## Behavior
- New package members are staged separately; the active generation remains readable during download.
- Every staged member is validated using exact byte size and SHA-256.
- One IndexedDB readwrite transaction marks the generation verified and switches the active-generation pointer.
- Download abort, quota failure, write error, integrity mismatch, and transaction abort do not publish the new generation.
- Repair hashes every active member, copies healthy records into the new generation, and calls the download callback only for missing/corrupt members.
- Cleanup refuses to delete the active generation; abandoned staging cleanup is explicit.

## API
`createRepository({indexedDB, crypto, dbName})`
`stageAndCommit(manifest,generation,downloadMember,{signal,expectedActiveGeneration})`
`repair(manifest,newGeneration,downloadMember)`
`getStatus(region)`, `readMember(region,generation,key)`, `verifyGeneration(manifest,generation)`, `removeStaging(region,generation)`.

## Fault-injection suite
The Node test double injects quota exceptions, partial-download abort, and transaction-commit abort. It also corrupts or removes one stored member to verify that repair fetches only that key. The test double models transaction atomicity; it is not a browser implementation.

## Known limitations
- Not wired to actual app code, Service Worker, package downloader, catalog or PMTiles loader.
- No HTTP range/ETag resume, quota reservation, progress UI, cross-tab lease, or automatic staging cleanup.
- A commit compare-and-swap protects against stale pointer changes, but separate tabs may still duplicate transfers.
- Real iPhone Safari eviction, crash, restart, and update behavior are not proven. Device testing remains mandatory before integration.
