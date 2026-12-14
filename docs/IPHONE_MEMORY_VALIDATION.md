# iPhone NAVI real-device memory validation plan

Status: test plan prepared; real iPhone/WebKit memory measurements are still pending. This document is not a release approval.

## 1. Known baseline and current loading path

The prior Chiba build report recorded:

- Compressed routing JSON: 77,303,759 bytes.
- Directed graph: 1,944,862 nodes and 4,173,048 directed edges.
- The current production-compatible path still reads the compressed package, decompresses it to a complete text string, and calls `JSON.parse`. The graph conversion then builds the app's object graph.

The exact decoded UTF-8 byte count, peak JavaScript heap, WebKit process peak, and point of any iOS page termination have not yet been measured on an iPhone. Do not infer those values from the compressed file size or from CI.

## 2. Memory reductions now applied to the JSON path

The JSON path remains the authoritative production graph format. The experimental NAVICSR1 path is not enabled.

The following source/build changes are now applied by the validated runtime patch pipeline:

1. **Incremental source release:** with `consume:true`, each source node object is set to `null` in `raw.nodes` immediately after its coordinates and adjacency slot have been copied into the runtime graph. The entire `raw.nodes` dictionary is then released after the node loop. Each source edge object is likewise set to `null` after conversion, then the source edge array is released.
2. **Single coordinate pair:** runtime OSM nodes retain `id/lon/lat`; redundant `x/y` duplicates are not stored.
3. **Lazy spatial indexes:** node and GPS segment indexes are built only when the corresponding nearest-node or nearest-segment operation first needs them.
4. **Compact segment records:** the runtime segment entry keeps `from/to/edge`; unused bounding-box values are used as local build variables and are not retained on every segment object.
5. **Sparse route overlay:** virtual route start/goal nodes use prototype-based overlays instead of copying the entire node and adjacency dictionaries for every route calculation.

The source-level regression tests check that routing data, road attributes, turn restrictions, nearest-node results, GPS snap candidates, and overlay base objects remain intact.

### Theoretical field-payload estimate (not an observed heap saving)

Using the prior build counts and an explicit 8-byte-per-numeric-value assumption:

| Removed stored values | Calculation | Bytes |
|---|---:|---:|
| Duplicate node x/y | 1,944,862 × 2 × 8 | 31,117,792 |
| Four retained segment bounds | 4,173,048 × 4 × 8 | 133,537,536 |
| **Total** | | **164,655,328 (about 157.0 MiB)** |

This is only a numeric field-payload estimate. JavaScript object headers, property descriptors, hidden classes, dictionary capacity, strings, garbage-collection timing, and engine-specific representation are excluded. The actual WebKit heap reduction can be materially different and must be measured on a device.

Incremental nulling makes source node objects eligible for collection earlier; it does not force an immediate garbage collection. The complete decoded JSON text and parser allocation still exist during the current `JSON.parse` path. That peak remains a release blocker until measured or the JSON parser path is replaced with a fully validated streaming/binary loader.

## 3. Device and environment record

For each run, record:

- Device model and exact iOS version/build.
- Safari version, or Home Screen web app.
- Free device storage before the run.
- Wi-Fi/mobile-network state.
- Build commit SHA and Actions run URL.
- Whether the run is first install, cold start, warm start, or offline relaunch.

Project test candidates previously discussed include iPhone XR, iPhone 12 mini, and iPhone 13. Record the exact device/iOS combination actually tested; do not assume they share the same memory behavior.

## 4. Test sequence

Run each sequence three times on each available target model. Clear the prior app/site data only for the explicit first-install test; keep a separate warm/offline test with the region already downloaded.

| Stage | Action | Record |
|---|---|---|
| A. First launch | Install/open the PWA online, before downloading a region | Startup duration, console errors, initial memory baseline |
| B. Region download | Download the Chiba offline package once | Downloaded bytes, duration, remaining device storage, quota/preflight result |
| C. Decompression | Load the saved routing package | Compressed Blob bytes, decoded text UTF-8 bytes/character count, elapsed time |
| D. JSON parse | Parse the decoded routing text | Parse duration, node/edge/restriction counts |
| E. Graph conversion | Run `NaviOSMGraph.toGraph(raw,{consume:true})) | Conversion duration, resulting graph counts, memory before/after |
| F. Secondary indexes | Build POI and address indexes | Counts, elapsed time, memory peak |
| G. Map first use | Open the map, ensure local MapLibre/PMTiles/glyph/sprite rendering | First render duration, missing-resource errors |
| H. GPS matching | Obtain a location and run nearest-segment matching | Candidate count, selected road, duration, correctness |
| I. Route | Calculate fastest and shortest routes; exercise toll avoidance and turn restrictions | Route found/no-route result, distance, duration, legality, calculation time |
| J. Offline restart | Force-quit the app, enable Airplane Mode, relaunch from Home Screen | Whether map, glyphs, search and route load without network |
| K. Repeated use | Repeat GPS snap and reroute; return to map and search | Memory trend, repeated allocations, hangs, reload/termination |

A run fails if the page reloads/terminates, a route result differs from the reference, a required local style/glyph/sprite cannot be loaded, or offline relaunch needs the network. A single successful run is not enough; require three consecutive cold/offline cycles on each target device.

## 5. Capturing real WebKit memory

### With a Mac (Apple remote Web Inspector)

1. On iPhone, open **Settings → Apps → Safari → Advanced** and turn on **Web Inspector**.
2. Connect the iPhone to the Mac with a cable and approve **Trust This Computer** if prompted.
3. On Mac, open Safari settings and enable the developer features/Develop menu.
4. In Safari's **Develop** menu, select the connected iPhone, then select the NAVI entry under **Home Screen Web Apps** while the PWA is in the foreground.
5. Open **Timelines** and record memory/CPU activity across stages A–K. Capture a recording or screenshots at:
   - immediately before loading the routing package;
   - after decompression;
   - after JSON parsing;
   - after graph conversion and garbage collection opportunity;
   - after POI/address indexes;
   - during GPS snap and route calculation;
   - after offline relaunch and repeated routing.
6. Inspect the **Network** and **Storage** tabs as needed to confirm the regional routing package is not duplicated into Cache Storage and that Service Worker shell assets are local.

Apple documents that Web Inspector can inspect Home Screen web apps and that Timelines records memory and CPU activity:
- https://developer.apple.com/documentation/safari-developer-tools/inspecting-ios
- https://developer.apple.com/documentation/safari-developer-tools/web-inspector

### Without a Mac

The functional iPhone checks in stages A–K can still be performed. However, a normal iPhone Safari page does not provide the same remote WebKit heap timeline. App-level duration/count diagnostics and the browser's behavior can be recorded, but they are not a substitute for peak-memory measurement. Mark the memory-measurement result as **not measured**, not pass.

## 6. Result sheet

Create one row per test run:

| Field | Value |
|---|---|
| Device / iOS build | |
| Commit SHA / Actions run | |
| Run type (cold/warm/offline) | |
| Compressed routing bytes | |
| Decoded text bytes / chars | |
| Decompression time | |
| JSON parse time | |
| Graph conversion time | |
| POI/address index time | |
| Web Inspector peak memory | |
| Memory after graph conversion | |
| Map first-render time | |
| GPS snap time / selected road | |
| Route calculation time / route distance | |
| Offline relaunch result | |
| Reload, termination, or error | |

## 7. Release gate

- Keep the JSON graph as the active route graph until iPhone tests pass.
- Do not enable NAVICSR1 in the app merely because its binary builder/experimental Dijkstra tests pass. It still lacks production road-name/route-instruction and complete spatial metadata parity.
- Do not call the memory issue solved until the real WebKit measurements are recorded on the lowest-memory supported target and all three repeat runs complete without a reload or termination.
- If the measured JSON path remains unstable, the next engineering milestone is a production-compatible streaming JSON parser or compact graph package with complete route instructions, spatial matching, restrictions, road names, and differential-test coverage.
- No PR merge, GitHub Pages publish, Firebase Preview deployment, or live deployment is implied by this plan.
