# Run #153 iPhone Memory / Storage Baseline

## Purpose and measurement boundary

This note aligns the latest verified Chiba build sizes with the existing Step 1 load diagnostics and PMTiles chunk-streaming work. It does not change the data loader, graph representation, download pipeline, Service Worker, or schema.

A decompressed file size is not a measured Safari heap or WebKit process-memory value. JavaScript string/object overhead, graph objects, spatial indexes, ArrayBuffers, IndexedDB buffers, MapLibre/PMTiles caches, GPU allocations, and browser/network buffering are separate contributors. Do not convert the 937 MB JSON file size into an assumed iPhone RAM figure.

## Run #153 package values

Run #153 completed successfully and uploaded the following artifacts:

| Asset | Size | Meaning |
|---|---:|---|
| Complete Chiba offline package ZIP | 188,240,462 B | GitHub Actions artifact archive |
| Routing JSON gzip | 77,330,834 B | Compressed schemaVersion 3 routing payload |
| Routing JSON decompressed file | 937,743,371 B | Streamed file-size measurement, not RAM |
| PMTiles archive | 99,001,018 B | Offline map archive |
| Standalone NAVICSR1 binary | 98,468,918 B | Experimental graph representation, not used by the PWA |
| CSR artifact ZIP | 39,795,131 B | Standalone experimental CSR archive |
| POI gzip / expanded | 4,811,538 B / 29,449,657 B | Separate POI asset |
| Address gzip / expanded | 502,472 B / 2,867,028 B | Separate address asset |

Run #153's CSR binary and PMTiles hashes were identical to Run #149. The Run #153 routing JSON graph body was also byte-identical to Run #149 through the node, directed-edge and turn-restriction sections; the additional bytes are in the diagnostic metadata tail. This means the additional cross-tab diagnostics did not change the core graph arrays.

## Existing load and recovery boundary

The Step 1 design keeps schemaVersion 3 JSON.gz as the default path. Its documented load sequence is:

`DecompressionStream("gzip")` → `Response(...).text()` → `JSON.parse()` → `NaviOSMGraph.toGraph()`.

The diagnostics wrap public methods and collect local-only stage timings for asset lookup, gzip/text decode, JSON parse, graph conversion, POI/address decode and parse, initial search, nearest-segment operations, and path search. These timings can identify the slow stage, but do not directly measure WebKit process memory.

A graph-load marker and map-only Safe Mode protect against repeated automatic graph-load failures. After an interrupted load, the next startup can show the local PMTiles map while routing remains disabled until explicit retry. This is recovery behavior, not proof that a large graph load fits the device.

## PMTiles storage boundary

The PMTiles streaming candidate reads the response body incrementally, assembles one catalog-sized chunk at a time (4 MiB in the current Chiba catalog), verifies SHA-256 before IndexedDB writes, and serves later byte ranges from verified stored chunks. It retains a Blob-backed legacy reader for existing installs.

The design avoids deliberately constructing one complete ~99 MB response Blob. It does **not** mean the entire WebKit process uses only 4 MiB: the current chunk, browser buffers, IndexedDB transaction buffers, requested byte ranges and rendering caches add memory.

The CI test evidence includes synthetic stream boundaries, cross-chunk range reads, corruption/abort behavior, transaction-double persistence/reload, legacy Blob compatibility, and validation against the actual Chiba PMTiles archive/catalog. These do not replace a physical iPhone Safari quota, RAM, crash-recovery, offline-rendering, or long-drive test.

## CSR boundary

NAVICSR1 is a separate experiment. The 98,468,918-byte binary is not the PWA's default routing loader and must stay default-off. It does not currently replace all JSON responsibilities such as road names, route geometry, spatial snap indexes, and all restriction semantics. A smaller binary file alone is not evidence of an end-to-end faster or safer iPhone route engine.

## Next independent measurements

1. Re-run the latest package's stage diagnostics on a real iPhone, recording device model, iOS/Safari version, storage free space, network mode, and whether the run is cold or warm.
2. Record decode, parse, graph conversion, POI/address parse and first-search durations separately. Preserve the diagnostics privacy rule: no search text, addresses, coordinates, destinations, GPX, edge IDs, or route geometry.
3. Measure physical-device memory using an explicitly documented device-level method; do not substitute `performance.memory` for WebKit process RAM.
4. Test Safe Mode after a deliberately interrupted load and confirm map-only operation and explicit retry recovery.
5. Compare the existing non-consuming schemaVersion 3 graph conversion with the isolated `toGraph(..., {consume:true})` optimization candidate using the same JSON.gz bytes. The candidate must prove the raw parsed object is no longer needed after conversion and must not corrupt shared references.
6. For PMTiles, test real Safari IndexedDB quota pressure, transaction abort, reload, offline MapLibre range reads, previous-generation preservation, and cleanup after failed install.

## Acceptance boundary

No CSR default switch, graph split, schema migration, or runtime memory claim is approved by this note. Preserve schemaVersion 3 JSON.gz, keep CSR experimental/default-off, and treat physical iPhone Safari validation as a separate required gate.
