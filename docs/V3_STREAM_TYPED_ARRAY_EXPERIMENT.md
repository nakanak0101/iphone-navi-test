# Schema-v3 streaming typed-array converter experiment

Status: isolated experiment only. Not loaded by the PWA and not a production format decision.

## Goal
Avoid a single decompressed routing JSON string and full JSON object graph by scanning the gzip decompression stream and converting bounded record batches into compact typed arrays. The converter deliberately uses browser-standard APIs only and has no Node-specific runtime dependency.

## Evidence carried forward
The external prototype reported 11.8 seconds and 397 MiB peak RSS on a host Node process for a 894 MiB expanded stream, producing 129 MB of typed arrays. It matched 13 of the 14 binary sections. The only differing section was edge_way_index; direct inspection showed the reference CSR reserves index 0 (manifest ways=392250, actual minimum index=1), whereas the first prototype began real way IDs at index 0. Those external measurements prompted this independent repository experiment.

## This branch's corrections
- Reserve Way index 0 to match tools/build_csr_binary.py.
- Replace Node-only byte-buffer helpers with Uint8Array slices and a bounded concatenation helper.
- Compile supported via-node turn restrictions into the same six typed arrays used by NAVICSR1, with the reference builder's skip counters.
- Reject unsafe node IDs, invalid way IDs, invalid layer values, unknown endpoints, truncated input and unrecognized node JSON shape.
- Return node coordinate views with exact nodeCount lengths, rather than exposing unused capacity.
- Use exact equality for every one of the 14 CSR sections; no coordinate tolerance.
- Add a browser-like VM test with Node globals absent, plus a small route-search adapter parity test for shortest/fastest cost, reachability, toll avoidance and the via-node restriction fixture.
- Keep the converter in experiments/ and never import it from production app.js.

## Reproduced full-data results (2026-12-31)
The current N4 Run #169 candidate gzip was converted and compared in GitHub Actions against a NAVICSR1 binary built from the exact same gzip input.

| Measurement | Run #46 | Follow-up Run #49 |
|---|---:|---:|
| Compressed input | 77,439,399 bytes | 77,439,399 bytes |
| Decompressed stream | 938,952,415 bytes | 938,952,415 bytes |
| Nodes | 1,945,027 | 1,945,027 |
| Directed edges | 4,173,293 | 4,173,293 |
| Ways including reserved index 0 | 392,282 | 392,282 |
| Turn restrictions seen / compiled | 610 / 598 | 610 / 598 |
| Typed-array byteLength total | 134,895,267 bytes | 134,895,267 bytes |
| Streaming conversion time | 15,140 ms | 9,084 ms |
| Conversion-only sampled process RSS | Not separated | 409,702,400 bytes (~390.7 MiB) |

Both runs matched all 14 NAVICSR1 sections exactly, including edge_way_index and all via-node restriction arrays. Twelve turn restrictions were skipped by both converter and reference builder (four from-way references and eight to-way references missing). Reference CSR size was 98,468,918 bytes. The builder took 39.086 seconds in Run #46 and 26.622 seconds in Run #49; these times vary with runner conditions.

Run #49 sampled process RSS every 25 ms and captured conversionPeakRssBytes immediately after conversion but before loading the reference CSR. The later comparison-process sampled peak was 485,060,608 bytes (~462.5 MiB) after the reference binary was loaded. Neither value is an iPhone Safari measurement or an OS high-water guarantee.

Run #52952735108 also passed the browser-like converter test, synthetic typed-Dijkstra route parity test, full-data 14-section comparison and the cumulative N4 regression/build/package checks.

## Memory allocation model
For the current Run #169 counts, the model estimates:
- One-pass tracked typed-array reservations: about 262.39 MiB. This includes 108 MiB of fixed edge blocks plus the final edge arrays, node arrays, hash, offsets, cursor and restriction arrays.
- Proposed two-pass tracked typed-array reservation floor: about 154.39 MiB. The count-pass degree array can be released after offsets are built, before the second pass fills the final arrays.

These are typed-array allocation estimates only. They exclude JavaScript Map/string dictionary overhead, bounded JSON batches, gzip/decompressor buffers, allocator fragmentation, Safari/WebKit/GPU and route-search workspace. They are not RAM measurements. The two-pass mode is a design plan only; no implementation or iPhone measurement is claimed.

## Known constraints
- This first corrected prototype still stores edge blocks and then copies them into final CSR arrays. Peak memory therefore exceeds final typed-array bytes.
- Edge records are parsed as bounded JSON batches; no complete document string or complete edge object array is materialized.
- The node-key/coordinate parser intentionally accepts the deterministic pinned collector format and rejects exponent notation rather than silently approximating it.
- The format covers the current supported via-node restrictions only. Via-way, conditional, vehicle dimensions and other unsupported semantics remain outside this experimental CSR format.
- The additional name/highway/layer arrays are checked by synthetic fixtures; the 14-section full-data binary differential does not cover those non-NAVICSR1 fields.
- A same-run CSR builder reference is generated from the same package gzip. This validates conversion equivalence to NAVICSR1, not complete production routing, GPS matching or all OSM semantics.

## Next experiments
1. Implement the two-pass replayable-Blob converter and compare exact arrays against this one-pass baseline and same-source CSR.
2. Measure pass 1/pass 2 time, sampled process RSS, storage and battery impact on a real iPhone.
3. Complete randomized route-equivalence, via-node restriction, GPS spatial coverage and map-match differential tests before considering any app integration.

SchemaVersion 3 JSON.gz remains canonical. No production JS, IndexedDB, Safe Mode, GPS, MapLibre/PMTiles, routing or saved data is modified.
