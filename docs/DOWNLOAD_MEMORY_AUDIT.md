# Download memory audit (Run #138)

Status: audit checklist; no production behavior changed.

## Verified source data
- Geofabrik Kanto: `kanto-261215.osm.pbf`, source date 2026-12-15; this was a fresh build in workflow run 49703370871.
- Routing gzip: 77,309,425 bytes, SHA-256 `3864005fa647c5bbfc422cc19df4c3841938bc20ef12a1e590c66796fe4668a6`; expanded JSON: 937,632,805 bytes (stream-decompressed size).
- PMTiles: 98,985,992 bytes, catalog-authenticated 4 MiB chunks.
- CSR v1.0: 98,468,141 bytes; 1,944,978 nodes; 4,173,284 directed edges; 392,250 way indexes; 597 compiled turn rows, 12 way-reference rows skipped.

## Memory sources
1. Browser/network response buffering.
2. One PMTiles 4 MiB chunk, stream-reader buffers, hash and IndexedDB copies.
3. Browser-managed IndexedDB transaction buffers.
4. POI/address Blob paths (~4.8 MiB and ~0.5 MiB compressed).
5. Routing gzip expansion, full JSON.parse object tree, graph conversion and spatial index. The ~937.6 MB expanded JSON is a high-risk peak; one full Python json.load attempt was killed in the audit environment.
6. CSR route workspace: Float64 g-score + Int32 parent arrays alone are about 50 MB at this graph size, plus heap/frontier.
7. MapLibre/PMTiles caches, glyphs, sprites, GPU and other WebKit native memory.

## Required metrics
- Keep Linux RSS, JS heap and WebKit process RSS distinct.
- Track max response reader chunk, current hash chunk, bytes persisted, active transaction count and abort cause class (no user location/search data).
- Simulate a 100 MiB response in uneven blocks and assert application-owned stream chunk never exceeds configured chunkBytes.
- On quota failure, old installed manifest remains usable; partial generation does not publish.
- Build-time analysis uses streaming/mmap scans; never json.load the entire routing object merely to extract test data.
- Label performance.memory as JS heap only.

## Next experiments
- Instrument exact duplicate/copy buffers in the PMTiles storage path.
- Evaluate incremental gzip decode and streaming JSON tokenization separately from CSR binary experiments.
- Avoid holding compressed bytes, expanded string and parsed object at the same time.
- Use /usr/bin/time -v for CI peak RSS only, never extrapolate it to Safari.
