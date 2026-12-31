# Schema-v3 streaming typed-array converter experiment

Status: isolated experiment only. Not loaded by the PWA and not a production format decision.

## Goal
Avoid a single decompressed routing JSON string and full JSON object graph by scanning the gzip decompression stream and converting bounded record batches into compact typed arrays. The converter deliberately uses browser-standard APIs only and has no Node Buffer dependency.

## Evidence carried forward
The external prototype reported 11.8 seconds and 397 MiB peak RSS on a host Node process for a 894 MiB expanded stream, producing 129 MiB of typed arrays. It matched 13 of the 14 binary sections. The only differing section was edge_way_index; direct inspection showed the reference CSR reserves index 0 (manifest ways=392250, actual minimum index=1), whereas the first prototype began real way IDs at index 0. These external measurements are reported, not independently reproduced by this repository until the new full-data workflow finishes.

## This branch's corrections
- Reserve Way index 0 to match tools/build_csr_binary.py.
- Replace Node-only byte-buffer helpers with Uint8Array slices and a bounded concatenation helper.
- Compile supported via-node turn restrictions into the same six typed arrays used by NAVICSR1, with the reference builder's skip counters.
- Reject unsafe node IDs, invalid way IDs, invalid layer values, unknown endpoints, truncated input and unrecognized node JSON shape.
- Return node coordinate views with exact nodeCount lengths, rather than exposing unused capacity.
- Use exact equality for every one of the 14 CSR sections; no coordinate tolerance.
- Keep the converter in experiments/ and never import it from production app.js.

## Reproduced Run #46 result (2026-12-31)
The current N4 candidate gzip was converted and compared in GitHub Actions against a NAVICSR1 binary built from the exact same gzip input.

- Compressed input: 77,439,399 bytes.
- Decompressed stream: 938,952,415 bytes.
- Nodes: 1,945,027.
- Directed edges: 4,173,293.
- Ways including reserved index 0: 392,282.
- Turn restrictions: 610 seen, 598 compiled, 12 skipped (4 from-way references and 8 to-way references missing), matching the reference builder.
- Typed-array byteLength total: 134,895,267 bytes (about 128.6 MiB).
- Streaming conversion elapsed: 15,140 ms on the GitHub runner.
- All 14 NAVICSR1 sections matched exactly, including edge_way_index and all via-node restriction arrays.
- Reference CSR size: 98,468,918 bytes; build time 39.086 seconds on the GitHub runner.

The earlier 414,031,872-byte process RSS value included loading the reference CSR binary for comparison. It must not be interpreted as converter-only peak memory or iPhone Safari RAM. The verifier now records conversion RSS before the reference binary is loaded, separately from the later comparison-process RSS. That measurement is reported in the next run.

## Known constraints
- This first corrected prototype still stores edge blocks and then copies them into final CSR arrays. Peak memory therefore exceeds final typed-array bytes. Reducing this peak is a separate experiment.
- Edge records are parsed as bounded JSON batches; no complete document string or complete edge object array is materialized.
- The node-key/coordinate parser intentionally accepts the deterministic pinned collector format and rejects exponent notation rather than silently approximating it.
- The format covers the current supported via-node restrictions only. Via-way, conditional, vehicle dimensions and other unsupported semantics remain outside this experimental CSR format.
- A same-run CSR builder reference is generated from the same package gzip. This validates conversion equivalence, not routing legality beyond the current CSR schema.

## Next experiments
1. Complete all-section exact comparison against a same-source CSR reference.
2. Create a two-pass / replayed-stream converter: pass 1 counts outgoing degrees and interns node/way/string dictionaries; pass 2 fills final CSR arrays directly. This should avoid retaining full edge block arrays while the final arrays are allocated, at the cost of a second gzip pass and second parse.
3. Compare peak RSS, wall time, storage, graph activation and route scratch memory.
4. Add randomized route-equivalence checks and GPS spatial coverage before considering any app integration.

SchemaVersion 3 JSON.gz remains canonical. No production JS, IndexedDB, Safe Mode, GPS, MapLibre/PMTiles, routing or saved data is modified.
