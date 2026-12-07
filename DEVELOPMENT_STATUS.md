# iPhone NAVI — current development status

Last updated: 2026-12-07

## Baseline and guardrails
- Repository: nakanak0101/iphone-navi-test
- Source archive: iphone_navi_v1_6.zip (V1.6.1 baseline)
- Integration branch: integrate/v1.6.2-source-20261205
- PR #2 targets improve/routing-barriers-v162 and remains Draft.
- Do not merge, publish GitHub Pages, or deploy from this integration work.
- Production PWA continues to use the JSON routing graph. NAVICSR1 remains a separate experiment and is not wired into production.

## Latest CI verification (commit 5c94ad6)
- Runtime validation Run #86: SUCCESS.
  - URL: https://github.com/nakanak0101/iphone-navi-test/actions/runs/47751019919
  - Covered V1.6.1 JS regression suite; barrier patch/Collector; Japanese search; Service Worker cache isolation; graph memory/spatial index; download preflight; storage persistence; CSR binary builder/loader and typed-array routing simulations; in-memory track storage model; GPX 1.1 fixture contracts; isolated orientation/GPS contracts; V1.6.3 routing spec simulations; Python/syntax/static checks.
- Chiba build Run #83: SUCCESS.
  - URL: https://github.com/nakanak0101/iphone-navi-test/actions/runs/47751019940
  - All 25 workflow steps passed, including real Chiba artifact generation, release validation, CSR experiment build, and uploads.
- The GPX and track-storage suites are simulation/fixture tests, not production GPX parser or IndexedDB repository integration.
- Orientation/GPS contracts are isolated deterministic tests, not connected to the production map controller.
- CI success is not physical iPhone Safari validation.

## Chiba build artifact audit
- Full PWA artifact ID: 16031748457; compressed ZIP size 187,955,987 bytes; 1,113 entries; total uncompressed entry bytes 194,422,870; ZIP CRC test passed.
- The workflow touches a `.nojekyll` marker before uploading, but the downloaded Actions artifact does not contain that hidden file (the artifact upload step does not enable hidden-file inclusion). This does not affect the validation/download-only ZIP; if Pages hosting is ever authorized, explicitly include hidden files or add the marker after extraction.
- CSR experiment artifact ID: 16032815211; ZIP size 39,739,901 bytes; contains a 98,337,367-byte NAVICSR1 binary and metadata; ZIP CRC test passed.
- Diagnostics artifact ID: 16032535926; ZIP size 2,052 bytes; ZIP CRC test passed.
- Chiba graph: 1,942,216 nodes; 4,167,881 directed edges; 90,552 POIs.
- Payload files:
  - chiba-routing.json.gz: 77,200,937 bytes; SHA-256 d27320dd63f13a3d0804654006785ad28a859016e194cdc67bde4e732e3f1cfc.
  - chiba-poi.json.gz: 4,802,398 bytes; SHA-256 a9621cf58913f85cfdcb75e46bb3efea9c8c1c70cca0b41478e9e0dfd1e5ac83.
  - chiba-addresses.json.gz: 502,175 bytes; SHA-256 89cf37e49abacb36d0fa4ea546627c8aa04a17fa8cfe7f80f9a74d0bab7c7c7d.
  - chiba.pmtiles: 98,893,167 bytes; PMTiles v3 header. Full-file SHA-256 c64aff7d75923d12f81a7fbe7853bab7cd5ec8c1d4e6faefac97e3e63ab1840e. Header section ranges (root/metadata/leaf/tile) are within file bounds.
- Artifact SHA-256 values for routing, POI and address compressed files match build-report.json exactly; byte sizes match.
- The PMTiles v3 root, metadata, leaf and tile-data ranges are in bounds. The app’s PMTiles reader also validates the header during regional package download.
- Offline map asset manifest lists 1,044 local assets; all 1,044 are present in the artifact. The four required MapLibre/PMTiles runtime files are present. The Service Worker cache key is iphone-navi-shell-v163-offline; region data requests are network-only/no-store and are not placed in the shell cache.
- Chiba build script wall time: 44 minutes 43 seconds. Peak RSS on the Ubuntu build runner: 6,742,028 KiB. This is build-runner memory, NOT iPhone Safari memory.
- Streaming payload report:
  - routing compressed 77,200,937 bytes; decompressed 936,405,941 bytes (12.129x).
  - POI compressed 4,802,398 bytes; decompressed 29,377,125 bytes.
  - addresses compressed 502,175 bytes; decompressed 2,863,652 bytes.
  - PMTiles 98,893,167 bytes (random-access archive; expansion ratio not applicable).
- Full routing JSON was not materialized into a single in-memory host object during this audit because it exceeds the host inspection memory budget. CI build/release validators and streaming gzip size/integrity checks succeeded. Do not infer an additional full semantic JSON walk from this audit.
- CSR metadata SHA-256 fcaedd256c2e3e43ea589d18ab18b8fd3d2e37374a646186d7117b00edfcdd0d matches the exact binary bytes and file size; NAVICSR1 header is 296 bytes, 1,942,216 nodes, 4,167,881 directed edges, 575 compiled restriction rows and 353 restricted via nodes.
- CSR experiment limitations: not consumed by PWA runtime; lacks road names, route geometry and GPS spatial index; does not encode via-way/conditional restrictions or vehicle dimensions/weight. Production JSON remains authoritative.

## Important iPhone memory gate
- Inspected the packaged app loading path: on startup, a saved Chiba region is automatically restored. The route blob is decompressed via DecompressionStream("gzip"), materialized as text, passed to JSON.parse, then converted by NaviOSMGraph.toGraph(raw, {consume:true}).
- consume:true releases raw node/edge references incrementally during conversion, but the route JSON expands to approximately 936.4 MB of text before parsing; graph conversion also constructs per-node/per-edge objects plus spatial and segment indexes.
- Exact Safari peak heap/RSS is not established. This is a high-priority real-device test and likely optimization target, especially on older/smaller-memory iPhones. Do not claim acceptable iPhone memory behavior until measured on supported devices.
- Potential follow-up design should compare streaming/typed-array loading versus the current JSON.parse/object-graph path, while preserving route correctness and restrictions. Do not switch production to CSR without differential, memory and device validation.

## Known routing limitations and safety posture
- OSM build report: 6,903 turn-restriction relations found; 587 compiled; 1,787 unsupported; 4,510 outside graph.
- via-way and conditional turn restrictions remain uncompiled. Same-way non-U-turn restrictions remain unsupported. Vehicle-specific dimensions/weight limits are not modeled. Conditional access/oneway is conservatively skipped. Unknown/unhandled restriction forms must not silently become unrestricted.
- The Chiba build report lists 21,274 unsupported-access ways skipped and 126 unsupported-oneway ways skipped.
- These limitations must remain visible in release notes and route-safety messaging.

## GPS track / orientation status
- Design and deterministic simulation groundwork exists in docs/NAVIGATION_UX_FEATURE_DESIGN.md, docs/NAVIGATION_UX_SIMULATION_CONTRACTS.md and tests/navigation-ux-contracts.test.js.
- No production app integration for track recording, GPX import/export or new orientation modes is claimed.
- Track persistence test uses an in-memory model, not IndexedDB.
- GPX test is a fixture-based parser/exporter simulation, not the production app parser.
- Real iPhone tests still needed for GPS, compass permission, orientation, track interruption/gaps, IndexedDB persistence, GPX round-trip, app switching, lock/force quit/resume, airplane mode and storage eviction.

## Next acceptance gates
1. Perform real iPhone Safari cold-start tests with Chiba already installed; record load time, peak memory/termination behavior, route response and battery/thermal behavior. Prioritize the 936 MB decompressed route JSON/object-graph conversion.
2. If memory is too high, prototype streaming/typed-array ingestion on a separate test branch or artifact and compare against the production JSON graph on deterministic route suites. Do not enable it without equivalence and real-device evidence.
3. Validate offline relaunch, map rendering, address/POI search, route calculation and GPS in airplane mode on actual iPhone models, including iPhone XR as a legacy-class test device.
4. Implement track recording/GPX only after inspecting and integrating with production location lifecycle and IndexedDB boundaries.
5. Extend routing restrictions only with OSM semantics, parser/compiler output and reference-vs-experimental route evidence.

## Development discipline
- Inspect source, CI logs and artifacts before claims.
- Keep changes small, additive and regression-tested.
- Keep CSR experimental until full differential, browser, memory and iPhone validation.
- Do not publish, deploy or merge PR #2.


## 2026-12-07 follow-up: memory strategy clarification
- Rechecked the current PR/branch and Issue #5. PR #2 remains open, Draft, unmerged; head is 4314c05bd23786204a27a5df53e9740532f3e9a8.
- Re-read docs/V1_6_4_IOS_MEMORY_ARCHITECTURE.md, docs/V1_6_4_CSR_BINARY_FORMAT_PROPOSAL.md and the existing memory/CSR tests.
- Important distinction: streaming tokenization of the Chiba gzip payload has already been demonstrated on the host (18.32 s; terminal Node heap ~15.4 MB; RSS ~151 MB) while recovering 1,941,701 nodes, 4,166,791 directed edges and 587 restriction records. This was parser-only; it did not build a route graph and is not an iPhone benchmark.
- A separate host-side object-builder experiment reached ~1.04 GB RSS after building all node objects/adjacency/spatial structures, before edge ingestion; at 500,000 edges RSS was ~1.17 GB and the run was stopped. Therefore, removing the giant JSON string/JSON.parse peak is necessary but not sufficient if the existing object-per-node graph remains.
- Existing synthetic 100k-node benchmark reports ~19.73% lower retained heap at one checkpoint when using consume:true, but it is a synthetic host measurement and does not establish Chiba-scale or WebKit behavior.
- Existing CSR format/loader prototypes store dense coordinates, CSR offsets/targets, costs/speeds/flags/way indexes and supported via-node restrictions. The binary is compact but not a full production replacement: names, route geometry, GPS spatial index, via-way/conditional restrictions and vehicle-profile dimensions/weights are not yet fully represented.
- Recommended next experiment sequence (no production changes): (1) rerun parser-only baseline; (2) stream records into compact typed arrays without constructing legacy graph objects; (3) measure typed-array persistent bytes plus Dijkstra workspace/heap separately; (4) compare deterministic directed-edge/cost/turn-restriction and GPS snapping fixtures to the JSON reference; (5) only then evaluate browser worker/IndexedDB chunk loading and real-device Safari. Keep any unsupported rule state explicitly unknown/conservative.
- Device validation remains a hard gate. Safari JS heap metrics may not expose total WebKit process memory, so record timings, termination symptoms and repeatable workload outcomes in addition to available browser metrics. No iPhone measurement is claimed in this update.


## 2026-12-07 CSR memory accounting follow-up
- Refined tools/estimate_csr_bytes.py so its output explicitly separates: (a) persistent graph arrays, (b) route-search workspace, and (c) optional peak scenarios. The CLI can model a heap-entry capacity, input copy and other resident bytes without presenting these assumptions as observed memory.
- Updated tests/test_csr_memory_estimate.py to assert Chiba arithmetic, optional heap/input-copy scenarios, zero-graph handling and invalid-input rejection.
- Added the estimate and scenario commands to .github/workflows/validate-runtime.yml.
- Local Python unittest execution passed 4 tests. Chiba calculation: CSR fixed typed-array payload 98,311,232 bytes; Dijkstra g-score plus parent arrays 50,001,504 bytes; binary heap is intentionally unknown unless capacity is supplied. Simple combined baseline without heap/input-copy/other resident allocations is 148,312,736 bytes. This remains arithmetic, not measured JS heap/WebKit RSS.
- Runtime workflow Run #89 (commit 42dd20f72f30f83aa8d5d2ce71e02342934cce45) was observed pending at check time; CI outcome is not yet known. The prior Chiba build Run #85 was in progress at check time; no success claim made.
- The real-data CSR builder currently decompresses gzip to a temporary JSON file, memory-maps it, builds a node-ID dense-index dictionary plus typed binary sections, then writes the final artifact. It is not a fully streaming gzip-to-typed-array pipeline and its build peak RSS still needs profiling. This must remain a separate build-time limitation.
- Production graph, app startup and route engine are unchanged. CSR remains experimental. PR #2 remains Draft and unmerged; no Pages publication or deployment.


## 2026-12-07 CSR strict restriction and stream-builder review
- Inspected the complete experimental CSR build path. For .gz input it currently writes the full decompressed JSON to a temporary file, mmaps it, constructs a full OSM node-ID -> dense-index Python dict, and holds the output arrays plus degree/cursor arrays. It avoids a Python JSON object tree but is not direct gzip-to-binary streaming, and peak builder RSS has not yet been measured.
- Added opt-in `--strict-restrictions` to tools/build_csr_binary.py. When enabled, any turn-restriction row that cannot resolve its via node/from-way/to-way aborts before writing the binary. Experimental default remains unchanged for backwards compatibility.
- Added strict-mode success/failure regression fixtures to tests/test_csr_binary_builder.py and a CI step to run these tests and Python syntax checks.
- Existing Chiba snapshot contained 587 supported-format restrictions and 12 unresolved way references; strict mode should reject that snapshot rather than silently claim completeness. This is a safety gate, not a claim that all OSM restriction forms are now supported.
- Latest Run #92 (runtime) and Run #87 (Chiba build) were pending when recorded. Several earlier runs were cancelled by subsequent commits; no CI success is claimed for the newest edits.
- Next optimization design: replace gzip -> full temporary JSON with incremental record parsing and disk-backed/external node-ID indexing; stream sorted/partitioned intermediate data to bounded binary staging sections; report process peak RSS, temp disk high-water, elapsed time and exact source/output counts. This is not yet implemented.
- Next correctness gates: compare source schema-v3 records to CSR directed endpoints, E7 coordinate rounding, length/speed encoding/fallbacks, flags, way dictionary IDs and turn restrictions; route differential tests on Chiba subgraphs; preserve names/geometry/spatial index and unsupported restrictions before production eligibility.
- Production app/runtime remains JSON-based and unchanged. CSR remains experimental. PR #2 stays Draft/unmerged; no Pages publication/deploy. Real iPhone Safari testing is still required.


## 2026-12-07 GitHub Actions monitoring / build retry diagnosis

- Rechecked PR #2: open, Draft, unmerged; branch head remains `02c60dfc11116497ecba2a99da6cbe2856e62dd1`. No merge, Pages publication or deployment was performed.
- Latest Runtime Run #92 (`07314e6`) completed successfully. The run executes legacy regression tests, barrier/search/cache/storage patches, CSR estimate/builder tests, graph and typed-Dijkstra sims, GPX/track/orientation contract simulations and static checks.
- Latest Chiba Build Run #87 (`5c2f91c`) failed at `Build Chiba basemap, routing graph, POI and address indexes`. Job logs prove the build script reached Geofabrik Kanto OSM extract download and `curl: (7) Failed to connect to download.geofabrik.de port 443` after all retries. No PBF was downloaded; Chiba data directory remained empty; offline manifest and build report were therefore absent. Runner diagnostics showed ~14 GiB memory available and 86 GiB disk free; this was not an OOM or disk-capacity failure.
- Earlier Chiba Run #83 (`5c94ad6`) succeeded and generated a complete package artifact of 187,955,987 bytes, plus standalone CSR experiment and diagnostics. This establishes that the build had passed on a prior commit/data-source access window; it does not validate current commit's latest CSR strict-mode edits or mean the package is current.
- Retry decision: do not modify source yet to address a transient external-host connectivity failure. Once a controlled retry is made, consider fallback mirror, checksum-pinned extract, cached artifact or a manually dispatchable input URL; do not silently accept partial/truncated PBF. The existing build shell should fail fast on an empty/invalid extract and preserve explicit error diagnostics.
- P0 implementation priority: add per-stage browser timing instrumentation (stored region restore, PMTiles local read, route gzip decompression, JSON.parse, graph conversion, POI/address load) without changing startup semantics. Label performance.memory-like readings as JS heap only; iOS WebKit process peak memory remains unavailable to reliable page-level APIs. Capture timestamps, payload bytes, reload/termination state and navigation readiness.
- P1 CSR strictness review: current regex counter `TURN_TOKEN_RE = rb'\\{\\"fromWay\\":'` counts only records beginning with fromWay. In strict mode, a turnRestrictions object missing fromWay or using an unsupported record shape may evade the counter rather than being rejected. Tests currently cover unresolved way/node references and edge shape but not missing-fromWay or unsupported kind/fields. Before relying on the label strict, implement a quote-aware JSON array/object counter or parser that counts every turnRestrictions array element, compare every element against supported schema, and fail closed in strict mode before producing output. Keep permissive experimental mode explicit/reporting-only.
- CSR builder current limitations: decompresses gzip to temp JSON; mmaps; holds full Python node-index dict and typed arrays. Need separate streaming parser + disk-backed/external node map experiment and report peak RSS, temporary disk high-water, elapsed time and source/output record counts. Do not wire CSR into PWA.
- GPX, track persistence, and orientation tests are isolated contract/simulation tests, not production integrations. Actual app GPS lifecycle, production XML parser and IndexedDB transaction API must be inspected before integration.
- Actual device checks still required: iPhone XR and a newer iPhone; cold startup, offline/airplane mode, local PMTiles range reads, address/POI search, routing/barrier behavior, GPS, lifecycle interruptions and storage eviction.
- Next safe execution: (1) manually retry Run #87 without code edits to determine if Geofabrik outage has cleared; (2) if success, verify/download artifact and compare manifest/checksum; (3) then make one grouped P0 timing + CSR strict-parser completeness update and rerun all CI. Avoid per-small-commit pushes because workflow concurrency cancels in-flight jobs.


## 2026-12-07 startup instrumentation and production GPS/camera characterization

- Chiba Build #90 attempt 1 failed at the Geofabrik Kanto PBF download with curl exit 7 / connection failure to download.geofabrik.de:443. The diagnostics artifact confirmed no PBF or Chiba output was created; runner resources were healthy (about 14 GiB available RAM and 86 GiB free disk). Attempt 2 was cancelled when the PR branch advanced to new commits; no Chiba package was produced by Run #90.
- Inspected the packaged V1.6.1 app source. North-up is already the default; the existing 進行方向 toggle enables GPS-course-up, not compass heading. Camera bearing reliability checks finite course in [0,360) and GPS speed >=1.5 m/s; it does not receive independent compass accuracy or heading-age metadata. Do not implement a duplicate North-up feature.
- Added production-module regression tests that load the actual js/camera.js and js/gps.js source in Node. Coverage includes 0/360 normalization, shortest-arc smoothing, course threshold, 2D/3D pitch, high-accuracy watch options, invalid coordinate rejection, defensive current-position copies, and queued callbacks ignored after stop/restart.
- Prepared an idempotent additive startup instrumentation patch for app.js. It records Blob reads, gzip decompression, JSON.parse, graph conversion, POI/address stages, PMTiles initialization and navigation-ready duration. Optional performance.memory snapshots are explicitly labelled JS heap; no WebKit RSS or peak-memory claim is made. Parsed source strings are released after parsing; no Object.keys() array is created for the full graph.
- Added a real-device acceptance checklist for iPhone XR and a newer iPhone covering offline relaunch, PMTiles, Japanese search, routing, GPS/course-up, storage pressure, lifecycle and evidence capture.
- These are test preparations and host-side tests only. No physical iPhone Safari pass is claimed. GPS track recording, GPX import/export, compass-based heading, via-way/conditional restrictions and production CSR remain unimplemented.
- Changes are staged on work/startup-gps-regression-20261207 to avoid cancelling the current Chiba Build #91. They will be brought into the PR branch after that build run is complete.


## 2026-12-07 CSR strict-mode scanner hardening (staged)

- Replaced the strict-mode raw brace-start count with a JSON-aware top-level array-value counter. It tracks string quoting, escaped characters and nested object/array delimiters, so braces inside strings or nested future payloads cannot inflate the relation count.
- Strict mode now compares successfully parsed via-node rules against every top-level array value, including non-object or unknown future records; malformed nesting and unterminated strings fail closed.
- Added direct regressions for escaped braces/quotes, nested unknown objects/arrays, primitive top-level items and malformed bracket nesting.
- This is still only the NAVICSR1 experiment's input validation. It does not add via-way/conditional support or connect CSR to production routing.
