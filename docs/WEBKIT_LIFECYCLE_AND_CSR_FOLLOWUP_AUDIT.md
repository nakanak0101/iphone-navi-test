# iPhone-like simulation and CSR follow-up audit

Date: 2026-12-21
Status: isolated test-only work. No production runtime code, package release, Pages or Firebase deployment is changed.

## A. WebKit lifecycle / storage probes

The branch adds two follow-up probes to the existing Run #165 WebKit app-shell simulation:

1. It emits a synthetic Page Visibility hidden -> visible transition and dispatches pageshow/focus events, then records the resulting event sequence. This tests the app's response to lifecycle event delivery; it does NOT reproduce iOS process suspension, BFCache restoration or jetsam.
2. It creates and deletes a private temporary IndexedDB database and performs one small write. It never opens or modifies the app's production IndexedDB database/stores. This is a basic IndexedDB transaction liveness probe, not a quota-exhaustion test. A true quota-full fault must be injected at the app's own storage abstraction in a separate transaction-contract test.

3. Run #32 added a standalone Blob structured-clone probe in a second isolated IndexedDB database before starting app-level storage fault injection. The run established:
   - A small string write in the independent quota/liveness probe succeeds.
   - The standalone Blob write fails in Playwright WebKit 27.2 on Linux (Blob probe write failed).
   - Earlier app-path attempts failed at assets.put with WebKit's UnknownError: Error preparing Blob/File data to be stored in object store.
   - The runner therefore records storageFaultInjection.result=BLOCKED, with zero scenarios executed. This is explicitly not a pass and does not certify download rollback, manifest preservation or cleanup.
   - The rest of the WebKit test continues and Run #32 completes successfully: app shell, Service Worker control, offline reload, viewport/overflow checks and synthetic visibility/pageshow/focus delivery are recorded in the report.

Run #32 evidence: Actions run 50749177843, commit 834b1cd57d0896fc7d3bc1b04ca6332a824171ff, report artifact 17415242632. The report identifies the engine as Playwright WebKit (Linux), not iOS Safari. Its context says hasTouch=true but reports navigator.maxTouchPoints=0; do not describe this as verified native touch input. Native iOS Safari storage and touch behavior remain unmeasured.

The original Run #5 established a passing baseline for Run #165 app-shell initialization, touch automation, synthetic geolocation, Service Worker control and offline shell reload. The follow-up must be treated as an extension and re-run before acceptance.

## B. Exact Run #165 CSR binary audit

Artifact:
- Run ID: 50584649410
- Artifact: chiba-routing-csr-experimental
- Artifact ID: 17350705587
- Binary: chiba-routing.csr
- Metadata: chiba-routing.csr.json
- Binary size: 98,476,462 bytes
- Binary SHA-256: 59717fb7a2191918a748f0911462451bb6b7d2cd16d341e95d16819a275ea582

Independent local audit results:
- NAVICSR1 magic and version 1.0 matched.
- Header size was 296 bytes.
- Counts matched metadata: 1,945,188 nodes; 4,173,606 directed edges; 375 restricted via-nodes; 598 compiled turn rows; 392,311 ways; 14 sections.
- The declared total size matched the actual file.
- All 14 section offsets were 8-byte aligned, non-overlapping, within file bounds and summed to 98,476,152 payload bytes.
- The final descriptor ended exactly at the file end.
- The last node-edge offset equalled 4,173,606 directed edges.
- Metadata reported 610 turn relations seen and 12 skipped (4 missing from-way, 8 missing to-way, 0 missing via-node).

These are format/integrity checks only; they do not certify routing equivalence or complete OSM restriction semantics.

## C. CSR runtime risks still open

From the existing typed-state Dijkstra implementation and Run #165 dimensions:
- gScore Float64Array: 33,388,856 bytes.
- parentState Int32Array: 16,694,428 bytes.
- Fixed workspace: 50,083,284 bytes (~47.76 MiB), before heap and route result.
- Graph arrays: 98,476,152 bytes.
- Minimum combined figure before priority heap: 148,559,436 bytes (~141.68 MiB).
- TypedMinHeap starts at 1,024 entries and doubles on capacity exhaustion. Its grow() allocates two new arrays then copies both old arrays before old buffers are eligible for reclamation. Peak during growth therefore includes the old and new heap buffers simultaneously.
- maxVisitedStates limits expanded states, not heap entry count/capacity. Stale queue entries can grow independently of that budget.
- The current search result reports final workspace byteLength, not peak capacity/resize-overlap high-water.

Before runtime consideration, implement a separately tested maxHeapEntries/maxHeapBytes budget with fail-closed semantics, expose high-water and resize-overlap estimates, and assert no partial path on exhaustion. Do not modify the active PWA route engine in this branch.

## D. Required next validation gates

1. Run the extended WebKit workflow against the exact Run #165 package and retain JSON/screenshot artifacts.
2. Test storage failure at the app transaction abstraction with fault injection (quota-like rejection, asset write failure, manifest commit failure); assert previous manifest remains usable and incomplete generation is cleaned.
3. Add CSR heap-capacity budget prototype only as an isolated experiment; verify deterministic budget exhaustion and no partial path.
4. Re-run the 90 directed IC/JCT origin-destination cases and 181 rural POI cases, comparing JSON-authoritative vs CSR reachability/path cost/one-way/turn restrictions.
5. Keep schemaVersion 3 JSON.gz authoritative, keep CSR default-off, and require actual iPhone Safari/XR validation for memory and process survival.

## Non-goals

- No integration of CSR into app.js.
- No JSON.gz schema or routing behavior changes.
- No changes to MapLibre/PMTiles.
- No merge, deployment, Pages, Firebase, or production switch.


## E. Latest CI verification (2026-12-21)

The updated branch head `e915d41a0c2bfac26646e07a90ad5ab3029f819a` completed the extended WebKit workflow successfully:
- Run #32: `50749177843` — PASS.
- Run #33: `50749794127` — PASS; report Artifact `17415462922`.
- Run #34: `50749801166` — PASS; report Artifact `17415218169`.

The Run #33 report records:
- Engine: Playwright WebKit 27.2 on Linux; iPhone 13 logical viewport emulation at 390×844 and 844×390, DPR 3.
- No horizontal overflow in portrait or landscape; Service Worker controlled, with 1,065 cached requests.
- Synthetic geolocation displayed an 8 m accuracy; offline reload retained the demo route and 7.6 km remaining.
- Synthetic hidden→visible lifecycle event delivery was recorded. This is not actual iOS process suspension or restoration.
- An isolated, small IndexedDB string-write probe succeeded. `storage.persist()` was unavailable in this environment.
- The separate Blob→IndexedDB structured-clone capability probe returned `BLOCKED` (`Blob probe write failed`). No app-level Blob storage fault scenarios ran; download rollback, manifest preservation and incomplete-generation cleanup remain unverified.
- Page errors: 0; console errors: 0; failed requests: 0.
- `performance.memory` was not available. The 77,317,862-byte routing gzip was integrity-checked and streamed on the host to count 937,708,008 expanded bytes; the 937 MB JSON was not parsed or loaded into WebKit.

These are Linux Playwright WebKit results, not native iOS Safari. The report shows `hasTouch=true` but `navigator.maxTouchPoints=0`, so native touch input is not verified. iOS memory limits, jetsam, background process suspension, permission UI, real GPS and thermal/power effects remain unmeasured.
