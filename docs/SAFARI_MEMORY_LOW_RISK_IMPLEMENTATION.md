# Low-disruption iPhone Safari memory candidates

Date: 2026-12-20
Status: isolated Draft implementation candidate; no production branch or package baseline changed.

## Exact package reviewed

GitHub Actions Run #165, artifact \`iphone-navi-chiba-offline-package\`, run ID \`50584649410\`.

Run #165 Chiba package report:
- 1,945,188 routing nodes and 4,173,606 directed edges.
- Routing: 77,317,862 compressed bytes; 937,708,008 decompressed bytes.
- POI: 4,813,891 compressed bytes; 29,462,086 decompressed bytes; 90,764 records.
- Address: 501,616 compressed bytes; 2,865,052 decompressed bytes.
- PMTiles archive: 99,002,828 bytes; random-access archive, not a decompressed JSON payload.

These are package/file measurements, not iPhone JS heap or WebKit process memory.

## Candidate A — defer POI/address parsing

Static app source audit found \`loadOfflineRegion(region)\` eagerly fetched and parsed POI/address after graph construction but before MapLibre startup. The only direct use of \`activePois\` and \`activeAddresses\` within \`js/app.js\` was destination search through \`routeTo(destination)\`.

This patch moves POI/address retrieval and JSON parsing to the first explicit destination search. It reuses \`NaviDataManager.getAsset(region,key)\`, existing IndexedDB manifest keys, existing gzip decoder, existing JSON schema, and existing \`NaviOSMGraph.searchName\`. No new storage format or network request is introduced for an installed region.

Source-level call-site audit (Run #165 app.js): the original app contains five `routeTo(` references: the function declaration, demo-start route, route-button callback, and two startup fallback calls. The patch converts the route function to async, makes demo startup await the default route, and leaves the button/startup call sites as fire-and-forget calls; the lazy loader catches read/parse failures internally and checks request/graph identity before continuing.

Safety details:
- one in-flight Promise is shared by concurrent searches;
- successful parsed records are cached for the active region;
- missing POI payload is treated as an empty POI list, preserving the previous address-only search possibility when address data exists;
- a failed read/parse clears the Promise so the next search can retry;
- address records are appended in order to the POI array, retaining one combined search array instead of separately retaining POI, address, and concatenated arrays;
- a generation/graph guard discards stale results after a region/map reload;
- the route button remains async-safe; demo start awaits its default route;
- route graph, one-way logic, turn restrictions, GPS snap and MapLibre rendering are unchanged.

Expected impact: less startup parse work and less memory overlap before map boot. It does **not** reduce routing JSON parse/graph-conversion peak, and the first destination search now pays POI/address parse latency.

Run #165 host-only comparison (Node v24, one run per mode, explicit GC checkpoints): POI JSON decoded text was 25,224,251 JS string code units and address text 2,567,531. Parsing both retained about 67.3MB heap after GC before combining. Baseline `pois.concat(addresses)` retained about 67.34MB at the final checkpoint; in-place append retained about 67.57MB (+~0.22MB in this run). Total elapsed time was 1.80s baseline vs 1.30s candidate in this single host run. This supports the startup deferral/repeated-search-allocation rationale, but does **not** demonstrate a lower retained heap; the candidate's combined array can retain slightly more capacity. These figures are Node host measurements, not iPhone Safari results.

## Candidate B — shorten per-file download object lifetime

The current downloader collects response chunks into an array, constructs a Blob, optionally creates an ArrayBuffer for WebCrypto SHA-256, then stores the Blob in IndexedDB. This candidate:
- releases the chunk-array references after Blob creation;
- moves fetch/read/hash/PMTiles validation/IDB write into a per-file async helper;
- returns only \`{key,bytes}\` to the region loop, not the Blob;
- limits helper-local Blob and digest-input references to one file lifecycle;
- records fetch/read-to-Blob/SHA256/IndexedDB durations and byte counts using local console diagnostics.

Important limitation: WebCrypto \`subtle.digest\` still requires a BufferSource, so the SHA-256 ArrayBuffer copy remains. This candidate shortens reference lifetimes; it does not claim to remove that checksum peak or guarantee lower Safari process high-water memory. \`performance.memory\` is reported only as JS heap when the browser exposes it, never as total WebKit process memory.

## Candidate C — graph conversion consume path

Existing \`toGraph(raw,{consume:true})\` remains opt-in and is applied by the existing V1.6.2 patch chain. It drops references to raw source nodes/edges as graph conversion progresses and avoids some temporary allocation patterns. This happens after \`JSON.parse\`, therefore it cannot prevent the large source-text + parsed-object overlap during parse. Do not represent it as a solution to parse peak.

## Candidate D — POI serializer slimming (kept separate)

PR #48 remains the separate candidate for reducing stored POI payload by promoting search fields and dropping the full tags map. Its existing exact-Run #158 transform result is not yet a full new Chiba PBF build or iPhone memory measurement. This PR does not cherry-pick or merge its serializer changes.

## Test gates

- Run patchers twice and require identical output.
- Node syntax checks for app/data-manager.
- Existing graph consume, storage preflight/persistence, Service Worker isolation, Japanese address search, package integrity tests.
- Lazy-loader contract: simultaneous calls, cache reuse, ordered results, failed fetch retry, missing/corrupt payload.
- Download path: identical size/hash checks, PMTiles header validation, single-file sequential loop, same manifest commit semantics, previous generation retained until new manifest commits.
- CI Run #50618782195 passed the exact archived app call-site audit, patch idempotency, syntax checks, and existing runtime regressions.
- A Node VM fault-injection test exercises success, second-file fetch failure, size mismatch, SHA-256 mismatch, asset IndexedDB write failure, and manifest commit failure. It verifies failed updates preserve the old manifest and clean the incomplete new generation. This is a transaction-contract simulation, not an iOS IndexedDB implementation test.
- The patcher now permits absent POI while still loading addresses; the exact Run #165 app source is tested to ensure the five known routeTo references remain accounted for.
- Full Chiba PBF rebuild and canonical 90 directed IC/JCT OD +181 rural POI checks are still required for data-shape or routing changes.
- Real iPhone Safari validation remains mandatory. Report JS heap, process memory (if available), device termination and phase timing separately.
- Full Chiba PBF rebuild and canonical 90 directed IC/JCT OD +181 rural POI checks are still required for data-shape or routing changes.
- Real iPhone Safari validation remains mandatory. Report JS heap, process memory (if available), device termination and phase timing separately.

## Non-goals and baseline invariants

- No changes to schemaVersion 3 JSON.gz, manifest asset keys, IndexedDB DB version/store/key conventions, route graph semantics, road eligibility, CSR default, MapLibre or PMTiles reader.
- No blanket filtering of track/service/services/rest_area.
- No merge, Pages deploy, Firebase deploy, public port, or production switch.
- Each candidate stays reversible and isolated; Draft/Open only.
