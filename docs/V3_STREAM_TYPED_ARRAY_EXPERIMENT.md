# Schema-v3 streaming typed-array converter experiment

Status: isolated experiment only. Not loaded by the PWA and not a production format decision.

## Goal and safety boundary
Scan the pinned schema-v3 JSON.gz stream in bounded record batches and create typed arrays without materializing the full decompressed JSON string or the full edge object graph. The original one-pass converter remains the comparison baseline; the two-pass implementation is separate.

SchemaVersion 3 JSON.gz remains canonical and authoritative. Neither converter is imported by the production PWA. No production app/data-manager, routing, GPS, MapLibre/PMTiles, IndexedDB or saved iPhone data is changed. No CSR default, format migration, merge or deployment is proposed.

## One-pass baseline
- Browser-safe converter uses browser-standard typed arrays and does not use Node Buffer in its converter module.
- Way index 0 is reserved to match the NAVICSR1 reference builder.
- Supported via-node turn restrictions are compiled into the same six reference arrays.
- Synthetic tests cover chunk boundaries, Way ID reservation, browser-like loading, and typed Dijkstra route parity for shortest/fastest, reachability, toll avoidance and via-node restrictions.
- The one-pass implementation stores fixed-size edge blocks, then allocates final CSR arrays and copies records during finish(). It remains unchanged as the baseline.

## Two-pass implementation
Separate file: `experiments/v3-two-pass-converter.js`.
- Pass 1 parses nodes and bounded edge batches, counts `outDegree[from]`, interns way/name/highway dictionaries, and records supported restrictions without retaining edge records or blocks.
- It prefix-sums the degree array, releases that temporary array before allocating final edge arrays, and keeps a per-node cursor.
- Pass 2 reopens the same immutable source and writes directly into final arrays. It checks node IDs/coordinates, counts, dictionary values, cursor completion, metadata, restriction arrays, expanded byte count and an FNV replay fingerprint.
- The FNV fingerprint is an accidental-mismatch guard, not cryptographic integrity. The caller must still pin the exact Blob and verify its byte count/hash/BUILD_ID before both passes.
- The experimental two-pass default edge batch is 5,000 records. 30,000 remains a comparison profile.

## Full-data correctness evidence (2026-12-31)
The N4 Run #169 input is 77,439,399 compressed bytes and 938,952,415 expanded bytes, with 1,945,027 nodes, 4,173,293 directed edges and 392,282 ways including reserved index 0. There are 610 turn restrictions; 598 compile and 12 are skipped (4 missing fromWay references, 8 missing toWay references).

Runs #55, #56 and #57 passed exact equality for all 14 NAVICSR1 sections against a reference binary built from the same gzip input. The same counts and restrictions also matched. Final graph typed-array payload is 134,895,267 bytes (~128.6 MiB).

## Memory model and measured batch behavior
The tracked typed-array reservation model estimates approximately 262.39 MiB for the one-pass implementation and 154.39 MiB for two-pass. This is an allocation model, not actual process RAM: it excludes JavaScript Map/string dictionaries, bounded JSON batches, gzip/decompressor buffers, allocator fragmentation, Safari/WebKit/GPU and route-search workspace.

Run #57 demonstrated that Pass 1 memory is sensitive to JSON batch size:
- 30,000-edge batch: 21,615 ms and 339,374,080 bytes (~323.7 MiB) sampled RSS.
- 5,000-edge batch: 20,719 ms and 268,652,544 bytes (~256.2 MiB) sampled RSS.
- The 5,000-edge setting reduced Pass 1 sampled RSS by about 20.8% and took about 4.1% less time on that GitHub runner.

### Measurement correction
Runs #55–#57 left the Pass 2 RSS sampler active while loading the reference CSR/manifest and doing differential comparison. Their reported Pass 2 RSS values are **not conversion-only measurements** and are excluded from one-pass vs two-pass memory conclusions. Run #58 changes the verifier to stop Pass 2 sampling immediately after `converter.finish()`, then measure reference verification RSS in a separate phase. All RSS is sampled Linux runner process RSS at 25ms intervals, not an OS high-water guarantee and not an iPhone Safari measurement.

## Next validation
1. Use Run #58 phase-local Pass 2 RSS and compare the 5,000 and 30,000 batch profiles.
2. Repeat with the exact immutable Blob read from IndexedDB on a physical iPhone Safari; measure process/lifecycle behavior, thermal load and battery impact safely.
3. Complete randomized route-equivalence, via-node restriction, GPS spatial coverage and map-match differential tests before considering any app integration.

No production data/runtime or saved data has been modified.
