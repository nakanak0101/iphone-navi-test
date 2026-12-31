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

This is an allocation model, not a process-RAM prediction. No iPhone Safari RAM estimate is claimed. GitHub runner RSS must be measured separately in the full-data run.

## Trade-offs and failure behavior
- Two gzip decompressions and two JSON scans increase CPU time, heat and battery use.
- The source must be replayable and immutable. For iPhone NAVI, both passes must read the exact same saved IndexedDB Blob, not two unpinned network fetches.
- If Safari is interrupted or any assertion fails during either pass, do not expose the partially filled graph to route search. Do not mark the graph complete; preserve the canonical schemaVersion 3 JSON.gz and existing Safe Mode.
- The final graph is not valid until Pass 2 completes all cursor, count, metadata, restriction and replay-source checks.

## CI acceptance gates
The cumulative N4 workflow now runs both the original one-pass baseline and the two-pass experiment against the same N4 candidate gzip and the same NAVICSR1 reference binary. Require exact equality for all 14 NAVICSR1 sections, node/edge/way counts and supported via-node restrictions, plus synthetic route parity and a replay-source mismatch test. Record both pass times, sampled host RSS and final array byteLength.

Still not verified:
- Real iPhone Safari/WebKit memory, thermal, responsiveness, battery, Blob streaming, backgrounding or process-termination behavior.
- Complete production route-engine/GPS spatial-index equivalence.
- Via-way, conditional, vehicle-dimension/weight and other OSM turn/access semantics not represented by NAVICSR1.
- The two-pass converter is not production-wired and must not change the PWA's default JSON.gz loading behavior.
