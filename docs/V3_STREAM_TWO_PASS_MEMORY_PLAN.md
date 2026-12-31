# Two-pass streaming converter memory experiment

Status: implemented as a separate isolated experiment; no production loader changes.

## Implemented flow

The implementation is in `experiments/v3-two-pass-converter.js`; it is not imported by the PWA.

### Pass 1 — count and index
- Parse node IDs and E7 coordinates, then build the open-addressed node lookup table.
- Parse edges in bounded JSON batches; validate endpoints and supported attributes.
- Increment `outDegree[from]`; intern Way IDs, names and highway values in deterministic source order.
- Do not retain edge records, per-edge objects or fixed-size edge blocks.
- Parse and compile supported via-node restrictions.
- Prefix-sum degrees, release the temporary degree array, allocate final CSR arrays and retain a fill cursor.

### Pass 2 — direct fill
- Re-open and gunzip the same immutable source Blob/file.
- Re-parse nodes and compare IDs and coordinates in order with Pass 1.
- Resolve endpoints and dictionary indexes, then write directly into final arrays at `cursor[from]++`.
- Do not create intermediate edge blocks or perform a final copy.
- Require exact node/edge counts, per-node cursor completion, matching metadata/restriction arrays, matching expanded byte count and a non-cryptographic FNV replay fingerprint.
- The fingerprint detects accidental mismatches only; the caller must still pin the same immutable Blob and verify its original byte count/hash/BUILD_ID.

## Reference data and allocation model
Current N4 Run #169 input: 77,439,399 compressed bytes; 938,952,415 expanded bytes; 1,945,027 nodes; 4,173,293 directed edges; 392,282 ways including reserved index 0; 610 turn restrictions (598 compiled, 12 skipped).

The typed-array reservation model estimates ~262.39 MiB for one-pass and ~154.39 MiB for two-pass. This is an allocation model, not a process-RAM or iPhone-RAM prediction. It excludes JavaScript dictionaries, parser/decompressor buffers, fragmentation, WebKit/GPU and route-search workspace.

## Verified full-data results
Runs #55, #56 and #57 succeeded. Both the unchanged one-pass baseline and two-pass converter matched all 14 NAVICSR1 sections exactly against a reference binary built from the exact same gzip.

- Run #55: https://github.com/nakanak0101/iphone-navi-test/actions/runs/52954442204
- Run #56: https://github.com/nakanak0101/iphone-navi-test/actions/runs/52955087445
- Run #57: https://github.com/nakanak0101/iphone-navi-test/actions/runs/52955443921

### Pass 1 edge-batch comparison — Run #57
| Edge batch | Pass 1 time | Pass 1 sampled RSS |
|---|---:|---:|
| 30,000 | 21,615 ms | 339,374,080 B (~323.7 MiB) |
| 5,000 | 20,719 ms | 268,652,544 B (~256.2 MiB) |

The 5,000-edge batch reduced Pass 1 sampled RSS by ~20.8% and was ~4.1% faster on that runner. It is the isolated two-pass default; 30,000 is kept as a comparison profile.

### Important RSS measurement correction
Runs #55–#57's Pass 2 sampler continued into reference CSR/manifest loading and differential comparison. Therefore those Pass 2 RSS values are **not valid conversion-only peaks** and must not be compared to one-pass conversion RSS. Run #58 captures the Pass 2 RSS maximum only until `converter.finish()`; reference verification RSS is sampled separately. All RSS is sampled every 25ms and is not an OS high-water guarantee or a physical iPhone measurement.

## Trade-offs and failure behavior
- Two gzip decompressions and two JSON scans increase CPU time, heat and battery use.
- The source must be replayable and immutable. Both passes must use the exact saved IndexedDB Blob, not two unpinned network responses.
- If interrupted or if an assertion fails during either pass, do not expose the partially filled graph to route search or mark it complete.
- Preserve the canonical schemaVersion 3 JSON.gz and existing Safe Mode.

## Not verified
- Real iPhone Safari/WebKit memory, thermal, responsiveness, battery, Blob streaming, backgrounding or process-termination behavior.
- Complete production route-engine/GPS spatial-index equivalence.
- Via-way, conditional, vehicle-dimension/weight and other OSM turn/access semantics not represented by NAVICSR1.
- Full-data checks cover all 14 NAVICSR1 sections; extra name/highway/layer arrays are covered by synthetic fixtures only.

## Run #58 measurement artifact
The cumulative CI run uploads a separate `run169-stream-experiment-metrics` artifact containing raw stage logs and a consolidated `report.json`, separate from the N4 device candidate ZIP.
