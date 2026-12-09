# iPhone Safari offline startup and PMTiles range experiments

Status: experimental design and test contracts only. This document does not claim iPhone Safari measurements.

## Scope and invariants

- Work only on `experiment/offline-cache-recovery-20261208`.
- Do not modify production PWA code, `main`, GitHub Pages, deployment settings, or merge PR #2.
- Keep the active package generation unchanged on any failed stage, quota error, digest mismatch, or abort.
- Separate Node/fake-IndexedDB simulation, CI artifact inspection, desktop browser measurements, and real iPhone Safari measurements in all reports.

## 1. Blob directly into IndexedDB

The current package store eagerly converts a Blob to a complete Uint8Array in `bytesOf()`, then writes an ArrayBuffer. Its integrity check also passes the complete stored ArrayBuffer to Web Crypto digest. The current Blob staging helper is only a measurement stub; it does not persist the Blob.

Experiment path:
1. Stage a Blob payload as a Blob value in a separate experimental IndexedDB object store/database. Do not change the existing packageFiles schema.
2. Hash Blob slices sequentially with an incremental SHA-256 implementation; retain at most one read chunk plus SHA-256 state.
3. Check manifest byte size and digest before committing the experimental generation pointer.
4. Read back the stored Blob and repeat size/digest checks.
5. Inject transaction abort, quota error, interrupted write and corrupt payload cases. Verify the old active generation remains selected.

Acceptance: test known SHA-256 vectors, arbitrary chunk boundaries (including 1, 63, 64, 65 bytes and multi-megabyte data), incremental-vs-Node crypto equivalence, restart and atomic pointer behavior. Do not claim Safari memory savings from Node tests.

## 2. PMTiles header and root directory byte-range reads

PMTiles v3 header is 127 bytes. Test a minimal first request for bytes 0-126, parse the header, then request only the root directory range specified by the header. Validate:
- HTTP 206, exact Content-Range start/end/total, identity content encoding, strong ETag consistency and exact body length.
- A server returning 200 to a Range request must be treated as a full response, never appended as a partial.
- Missing/weak/changing ETag, malformed Content-Range, gzip/content encoding, 416 and truncation must trigger safe restart/full-fetch behavior.
- Parse root directory entries and issue byte ranges only for the referenced leaf directory or tile data needed by the current viewport/zoom.
- Cache range blocks by archive identity (strong ETag plus archive digest/version); never mix ranges from different archives.
- Offline mode must read the corresponding local stored ranges; network must not be required after a verified archive is installed.

Use a deterministic in-memory HTTP range fixture first. Then inspect the exact verified Chiba PMTiles artifact from CI; do not regenerate/alter it during parser tests. Compare bytes returned for each range with the same slice from the full archive. Avoid implementing another PMTiles parser unless the current dependency cannot expose range reads.

## 3. Load only tiles needed by viewport

Use the PMTiles tile lookup to request only z/x/y tiles intersecting the visible map viewport, with a small bounded prefetch margin in the direction of movement. Keep:
- current viewport tile set,
- in-flight requests keyed by archive identity + z/x/y,
- decoded/render cache with a memory budget,
- cancellation of requests no longer relevant,
- an explicit offline-miss result.

Do not prefetch the entire Chiba archive. Validate antimeridian/world-wrap, zoom boundary, pan cancellation, repeated tile deduplication, cache eviction and airplane-mode behavior. Record requested tile count and fetched byte ranges for a fixed scripted pan/zoom path.

## 4. Startup timing: graph, POI, address

Instrument stages with monotonic performance marks:
- package open / manifest selection,
- routing payload read and decompression,
- CSR graph decode and validation,
- POI payload read/decompression/index build,
- address payload read/decompression/index build,
- first map frame and route-ready time.

Report cold start and warm start separately. For each stage record duration, compressed bytes, decoded bytes, record count, peak JS heap where the browser exposes it, and long tasks. Use existing synthetic data for repeatable CI tests; use the verified Chiba artifact for realistic payload sizes. A real device report must name iPhone model, iOS version, Safari version, storage state and whether airplane mode was enabled.

Existing `tests/graph-memory-benchmark.js` measures synthetic graph conversion and creates synthetic POI/address arrays; it is not yet a real three-payload startup benchmark. Extend it only after the real app's startup call sites and payload loading order are mapped from the exact source archive.

## Current verified limitations

- Latest Blob staging experiment CI passed, but it only proves its own simulated contracts.
- The existing Blob helper still retains all chunks and assembles a full-file buffer for Web Crypto; no streaming digest or IndexedDB Blob persistence is implemented by that helper.
- PMTiles rebuild run #48251351295 failed before the build step could finish because GitHub Actions could not connect to download.geofabrik.de. PMTiles validation and artifact audit steps were skipped; this is not a PMTiles parser failure.
- iPhone Safari device measurements remain outstanding.

## 5. Prefer the official PMTiles JavaScript reader

The PMTiles JS package already defines a Source interface with `getBytes(offset, length, signal, etag)`, a browser `FileSource` that uses `File.slice()` and `Blob.arrayBuffer()`, and a `FetchSource` that uses HTTP range requests. The official reader parses the PMTiles header and directories and resolves individual z/x/y tile requests. Do not duplicate this format implementation in the app.

Next code experiment: load the exact pinned PMTiles JS dependency already vendored in the V1.6.1 archive, inspect its version and API, and create a separate adapter whose `getBytes` reads ranges from Blob.slice() or the experimental IndexedDB range store. Inject that Source into PMTiles and verify that a scripted set of z/x/y requests touches only the header/root/directory/tile byte ranges required. Pin the dependency version; do not fetch a floating latest version during runtime. Verify whether the vendored MapLibre protocol adapter can use a custom PMTiles instance/source before wiring it to the map.

The standalone `pmtiles-range-experiment.js` is currently a test harness for our range transport contract only. It is not intended to replace the official PMTiles parser and should be removed or retained only as a test fixture after the official Source adapter is proven.
