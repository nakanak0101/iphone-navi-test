# IndexedDB staging and atomic package generations (experimental)

This module is not wired into the PWA or PR #2. It uses a separate database name `iphone-navi-offline-experiment` and stores regional files under immutable `(region, generation, key)` keys.

## Guarantees under test
- A new package generation is written separately; active bytes are never overwritten in place.
- Each member is checked against manifest byte length and SHA-256 with Web Crypto.
- The active-generation metadata is updated in a single IndexedDB readwrite transaction only after all staged records verify.
- A write, abort, digest, quota, or stale-generation error must leave the previous active pointer unchanged.
- Repair verifies the active generation, copies healthy members to a new generation, and requests downloads only for invalid keys.
- Staging generations are not automatically deleted on failure. Cleanup is explicit and refuses to remove the active generation.

## API
`createRepository({indexedDB, crypto, dbName, fault})` accepts browser IndexedDB/Web Crypto or test doubles.
`stageAndCommit(manifest,generation,downloadMember,{signal,expectedActiveGeneration})` stages a complete package.
`repair(manifest,newGeneration,downloadMember)` repairs invalid members only.
`getStatus(region)`, `readMember(region,generation,key)`, `verifyGeneration(manifest,generation)`, and `removeStaging(region,generation)` are diagnostic/maintenance helpers.

## Known limitations
- This is a first integration-neutral prototype. It does not perform HTTP fetches, range/ETag resume, quota reservation, automatic staging cleanup, download progress, or Service Worker coordination.
- The region manifest schema must be mapped to actual Chiba package files before integration.
- IndexedDB durability and eviction behavior must be validated on real iPhone Safari.
- Cross-tab serialization needs an explicit operation lease; active-generation compare-and-swap protects commit correctness but does not prevent redundant parallel downloads.
- Browser close/reboot behavior is not proven by the Node test double.
