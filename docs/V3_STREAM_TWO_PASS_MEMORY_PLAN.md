# Two-pass streaming converter memory experiment

Status: implemented as a separate isolated experiment; no production loader changes.

## Why a second pass
The one-pass prototype retains fixed-size edge blocks for all 4,173,293 directed edges, then allocates final CSR arrays and copies every block during finish(). On the Run #169 counts, its tracked typed-array reservation model was about 262.39 MiB, including about 108 MiB of edge blocks and about 91.54 MiB of final edge arrays.

## Implemented flow

The implementation lives in `experiments/v3-two-pass-converter.js`, separate from the one-pass baseline. It is not imported by the PWA.

### Pass 1 — count and index
- Parse node IDs and E7 coordinates and build the same open-addressed node lookup table.
- Parse edges in bounded JSON batches; validate endpoints and supported attributes.
- Increment `outDegree[from]`; intern Way IDs, names and highway values in source order.
- Do not retain edge records, per-edge objects or fixed-size edge blocks.
- Parse and compile supported via-node turn restrictions.
- Prefix-sum degrees, allocate final CSR arrays once, and retain a fill cursor.

### Pass 2 — direct fill
- Re-open and gunzip the exact same immutable source Blob/file.
- Re-parse the nodes and compare IDs and coordinates in order with Pass 1.
- Resolve endpoints and dictionary indexes, then write each edge directly into the final arrays at `cursor[from]++`.
- Do not create intermediate edge blocks and do not perform a final edge-copy pass.
- Require exact node/edge counts, per-node cursor completion, matching metadata/restriction arrays, and matching expanded-source byte count plus a non-cryptographic FNV-1a replay fingerprint.
- The FNV fingerprint is an accidental-mismatch guard, not a cryptographic integrity proof. The caller must still pin the same immutable Blob and verify its original byte count/hash/BUILD_ID before both passes.

## Estimated memory structure

For the current Run #169 input (1,945,027 nodes; 4,173,293 directed edges), the typed-array allocation floor is approximately 154 MiB before JavaScript Map/string dictionaries, parser/decompressor buffers, allocator fragmentation, WebKit/GPU overhead and route-search workspace. The major retained arrays are node IDs/coordinates, CSR offsets, final edge arrays, node hash table and fill cursor. Pass 1 also temporarily uses an out-degree array; it is released before Pass 2.

This is an allocation model, not a process-RAM prediction. Run #55's full-data host RSS was about 432.0 MiB during Pass 2, higher than the one-pass baseline's approximately 396.7 MiB despite the lower tracked typed-array reservation model. No iPhone Safari RAM estimate is claimed.

## Trade-offs and failure behavior
- Two gzip decompressions and two JSON scans increase CPU time, heat and battery use.
- The source must be replayable and immutable. For iPhone NAVI, both passes must read the exact same saved IndexedDB Blob, not two unpinned network fetches.
- If Safari is interrupted or any assertion fails during either pass, do not expose the partially filled graph to route search. Do not mark the graph complete; preserve the canonical schemaVersion 3 JSON.gz and existing Safe Mode.
- The final graph is not valid until Pass 2 completes all cursor, count, metadata, restriction and replay-source checks.

## CI acceptance gates
The cumulative N4 workflow runs both the original one-pass baseline and the two-pass experiment against the same N4 candidate gzip and the same NAVICSR1 reference binary. Run #55 passed exact equality for all 14 NAVICSR1 sections, node/edge/way counts and supported via-node restrictions, plus synthetic route parity and a replay-source mismatch test. Run #55's measured time/RSS results are recorded above. The phase-local RSS sampler is being corrected for future runs.

Still not verified:
- Real iPhone Safari/WebKit memory, thermal, responsiveness, battery, Blob streaming, backgrounding or process-termination behavior.
- Complete production route-engine/GPS spatial-index equivalence.
- Via-way, conditional, vehicle-dimension/weight and other OSM turn/access semantics not represented by NAVICSR1.
- The two-pass converter is not production-wired and must not change the PWA's default JSON.gz loading behavior.


## Run #55 full-data result (2026-12-31)
GitHub Actions [Run #52954442204](https://github.com/nakanak0101/iphone-navi-test/actions/runs/52954442204) — SUCCESS. Input: the same N4 Run #169 gzip (77,439,399 compressed bytes; 938,952,415 expanded bytes), 1,945,027 nodes, 4,173,293 directed edges, 392,282 ways including the reserved index, and 610 restrictions (598 compiled, 12 skipped).

Both the unchanged one-pass baseline and the new two-pass implementation matched all 14 NAVICSR1 sections byte-for-byte against a reference binary built from that same gzip. The two-pass run therefore passes the full-data structural equivalence gate, not merely the synthetic test.

| Metric | One-pass baseline | Two-pass |
|---|---:|---:|
| Conversion time / total two scans | 11,823 ms | 40,677 ms |
| Pass 1 count/index | — | 19,956 ms |
| Pass 2 direct fill | — | 20,574 ms |
| Sampled RSS before reference CSR comparison | 416,100,352 B (~396.7 MiB) | Pass 1: 339,165,184 B (~323.5 MiB); Pass 2: 453,074,944 B (~432.0 MiB) |
| Final typed-array payload | 134,895,267 B (~128.6 MiB) | 134,895,267 B (~128.6 MiB) |

Interpretation: the two-pass design removes retained edge blocks and avoids the final edge-block copy; the allocation model falls from about 262.39 MiB to about 154.39 MiB of tracked typed-array reservations (roughly 41.2% lower). However, the measured GitHub runner process RSS did **not** fall: the sampled second-pass RSS was about 36.9 MB (35.4 MiB; 8.9%) higher than the one-pass run in this same workflow. Total scan time was about 3.44x the one-pass conversion time. These are host-runner observations, not iPhone Safari results. The likely need to account for JS batch-object allocation/GC and retained pass-one state means that the structural array saving cannot yet be called a real device-memory win.

The verifier's original phase sampler carried the all-time maximum into the second-pass counter. Run #55's pass-two observed value was still higher than pass one's, but the sampler is being corrected so future runs report a fresh phase-local sampled maximum. RSS is sampled every 25 ms and is not an OS high-water guarantee.


## Run #56 repeat with corrected phase-local RSS sampler (2026-12-31)
GitHub Actions [Run #52955087445](https://github.com/nakanak0101/iphone-navi-test/actions/runs/52955087445) — SUCCESS. The verifier now starts a fresh sampled-RSS maximum at the beginning of Pass 2 rather than carrying forward the Pass 1 maximum.

Same input and exact 14-section differential checks passed:
- One-pass: 9,076 ms; conversion sampled RSS 411,500,544 bytes (~392.4 MiB).
- Two-pass: Pass 1 16,591 ms / 338,259,968 bytes (~322.5 MiB); Pass 2 16,898 ms / 449,585,152 bytes (~428.8 MiB); total 33,608 ms.
- The two-pass Pass 2 peak sample was approximately 38.1 MB (36.3 MiB; 9.3%) higher than the one-pass conversion sample. Total two-pass elapsed time was about 3.70x the one-pass time.
- All 14 NAVICSR1 sections matched exactly in both modes: coordinates, offsets, edge target/length/speed/flags/way indexes, and all supported via-node restriction arrays.

This confirms the Run #55 conclusion with phase-local sampling: smaller tracked typed-array reservation is not yet a demonstrated lower process RSS. The measured RSS is sampled Linux runner process RSS (25 ms interval), not iPhone Safari memory or an OS high-water guarantee.


## Next memory experiment
Run #57 adds a full-data comparison with a 5,000-edge JSON.parse batch against the default 30,000-edge batch. The goal is to see whether lowering the temporary JS object-batch footprint reduces sampled peak RSS enough to justify the additional parsing overhead. Both settings must still match all 14 NAVICSR1 sections.
