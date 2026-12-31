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

## Memory allocation model and two-pass result
For the current Run #169 counts, the tracked typed-array reservation model estimates:
- One-pass tracked reservations: about 262.39 MiB, including approximately 108 MiB of fixed edge blocks plus final edge arrays, node arrays, hash, offsets, cursor and restrictions.
- Two-pass tracked reservation floor: about 154.39 MiB, because the count-pass degree array is released after prefix sum and final edge arrays are allocated only once.

Run #55 implemented and executed both modes on the same full N4 input. Both matched all 14 NAVICSR1 sections exactly. Final graph typed-array payload was 134,895,267 bytes (~128.6 MiB) in both modes. However, the measured host process RSS was about 396.7 MiB for one-pass versus about 432.0 MiB during the two-pass fill pass; two-pass took 40.677 seconds versus 11.823 seconds for one-pass. Therefore, the smaller typed-array reservation model has **not** yet translated into lower process RSS or a speed win. The additional JSON batch-object allocation and garbage-collection behavior remain investigation targets.

These reservation figures are typed-array allocation estimates, not RAM measurements. They exclude JavaScript Map/string dictionary overhead, bounded JSON batches, gzip/decompressor buffers, allocator fragmentation, Safari/WebKit/GPU and route-search workspace. The Run #55 RSS values are sampled Linux runner process RSS values, sampled every 25 ms, not iPhone Safari results or OS high-water guarantees. The original two-pass RSS phase sampler is being corrected after Run #55 for cleaner phase-local sampling.



## Run #56 repeat with corrected phase-local RSS sampler (2026-12-31)
GitHub Actions [Run #52955087445](https://github.com/nakanak0101/iphone-navi-test/actions/runs/52955087445) — SUCCESS. The verifier now starts a fresh sampled-RSS maximum at the beginning of Pass 2 rather than carrying forward the Pass 1 maximum.

Same input and exact 14-section differential checks passed:
- One-pass: 9,076 ms; conversion sampled RSS 411,500,544 bytes (~392.4 MiB).
- Two-pass: Pass 1 16,591 ms / 338,259,968 bytes (~322.5 MiB); Pass 2 16,898 ms / 449,585,152 bytes (~428.8 MiB); total 33,608 ms.
- The two-pass Pass 2 peak sample was approximately 38.1 MB (36.3 MiB; 9.3%) higher than the one-pass conversion sample. Total two-pass elapsed time was about 3.70x the one-pass time.
- All 14 NAVICSR1 sections matched exactly in both modes: coordinates, offsets, edge target/length/speed/flags/way indexes, and all supported via-node restriction arrays.

This confirms the Run #55 conclusion with phase-local sampling: smaller tracked typed-array reservation is not yet a demonstrated lower process RSS. The measured RSS is sampled Linux runner process RSS (25 ms interval), not iPhone Safari memory or an OS high-water guarantee.

## Known constraints
- This first corrected prototype still stores edge blocks and then copies them into final CSR arrays. Peak memory therefore exceeds final typed-array bytes.
- Edge records are parsed as bounded JSON batches; no complete document string or complete edge object array is materialized.
- The node-key/coordinate parser intentionally accepts the deterministic pinned collector format and rejects exponent notation rather than silently approximating it.
- The format covers the current supported via-node restrictions only. Via-way, conditional, vehicle dimensions and other unsupported semantics remain outside this experimental CSR format.
- The additional name/highway/layer arrays are checked by synthetic fixtures; the 14-section full-data binary differential does not cover those non-NAVICSR1 fields.
- A same-run CSR builder reference is generated from the same package gzip. This validates conversion equivalence to NAVICSR1, not complete production routing, GPS matching or all OSM semantics.

## Next experiments
1. Profile allocation and garbage-collection pressure from bounded JSON edge batches; determine why the two-pass host RSS peak exceeded one-pass despite lower tracked typed-array reservations.
2. Compare a smaller 5,000-edge batch against the default 30,000-edge batch using the same full N4 input.
3. Test the exact immutable Blob path and memory/thermal/battery behavior on a real iPhone Safari.
4. Complete randomized route-equivalence, via-node restriction, GPS spatial coverage and map-match differential tests before considering any app integration.

SchemaVersion 3 JSON.gz remains canonical. No production JS, IndexedDB, Safe Mode, GPS, MapLibre/PMTiles, routing or saved data is modified.
