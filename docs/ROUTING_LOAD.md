# Routing load diagnostics — Step 1

Status: Step 1 implementation candidate. CI contract tests do not establish iPhone Safari memory or end-to-end performance. Keep the default production path on schemaVersion 3 `chiba-routing.json.gz`; CSR/NAVICSR1 remains a separate experiment and default-off.

## Revalidated package baseline

The latest locally inspected package in this handover is Workflow Run `49486660392`, source commit `57793e01813ffb98347ed1199d42f9d1ba88247b`:

- `chiba-routing.json.gz`: **77,306,946 bytes compressed**.
- Gzip payload: **937,612,000 bytes decompressed** (12.128× expansion).
- Build report: **1,944,936 nodes** and **4,173,198 directed edges**.
- The application path is `DecompressionStream("gzip")` → `Response(...).text()` → `JSON.parse()` → `NaviOSMGraph.toGraph()`.
- The expanded byte count is not the JavaScript string heap size. String representation, JSON object overhead, graph objects, typed-array/Blob backing stores, GPU allocations, and WebKit process memory are different quantities. Do not multiply the expanded byte count by an assumed factor and present it as measured memory.

The matching standalone CSR experiment in the same run is `chiba-routing.csr` **98,466,093 bytes** (ZIP **39,793,110 bytes**), with 1,944,936 nodes and 4,173,198 directed edges. This binary still lacks road names, route geometry, and a GPS spatial index; it also does not encode via-way/conditional turn rules or vehicle dimensions/weight limits. It is not used by the PWA's default loader.

Older package notes cite 77,303,759 / 937,580,555 bytes and an approximately 98,462,501-byte CSR. Those values are from an earlier artifact and must not be copied into reports for Run `49486660392`.

## Step 1: crash-loop protection and measurement

- A graph-load marker is written before loading and cleared only after successful activation. It records fixed mode `json`, `startedAt`, region, phase, and build identifier; the old `attemptedAt` field remains for marker compatibility.
- On an interrupted prior attempt, startup stays in Safe Mode and does not auto-load the routing graph. The recovery branch opens the locally stored PMTiles map only; routing remains disabled until the user explicitly retries. The visible Retry control is outside the closed Settings dialog.
- This Step 1 branch deliberately does **not** apply the graph-consuming `toGraph(..., {consume:true})` optimization. The baseline non-consuming schemaVersion 3 conversion is measured first so its timings remain comparable; setting the local `raw` reference to `null` after conversion does not reduce the conversion peak.
- Stage metrics use `performance.now()` and fixed stage names. They cover routing asset lookup, gzip/text decode, JSON parse, graph conversion (including spatial index construction), POI/address decode and parse, initial search, GPS/start/destination `nearestSegments`, and `findPath`.
- Search indexing is lazy in `searchIndex()` and is cached per record in a `WeakMap`. Therefore the first search duration is honestly labelled **initial search (index generation + query)**; it is not presented as a pure index-build duration.
- The Step 1 diagnostics and map-only Safe Mode patchers add code in `app.js`, `index.html`, and a new `js/stage-diagnostics.js`; they do not edit `osm-graph.js`, `router.js`, or `navigation.js` bodies. Instrumentation wraps public `NaviOSMGraph` / `NaviRouter` methods at runtime.
- Diagnostics are local in-memory aggregates only. They do not persist or transmit data and do not record search text, addresses, coordinates, headings, destinations, GPX, route geometry, edge IDs, or timestamps. Asset size is labelled as the compressed source Blob size, not the decoded JSON string size.
- `performance.memory`, when available, is JavaScript heap telemetry only. It is not WebKit process RAM or a complete memory high-water mark. Safari may not expose it. Step 1 does not claim a process-memory measurement.
- Build SHA and CI run ID are read from packaged `data/build-info.json`. A source tree without that packaged file displays an unavailable status rather than inventing provenance.

## Evidence boundary

CI tests can validate patch idempotence, wrapper behavior, privacy boundaries, syntax, and the Safe Mode state contract. They cannot prove iPhone Safari's process memory, tab-eviction behavior, forced-termination recovery, actual local PMTiles rendering, GPS accuracy, or long-distance routing. Record those only after a physical-device test with model and iOS/Safari version. Do not use Node heap values as Safari results.

## Next gates

1. Complete Step 1 on the exact current candidate and inspect CI output.
2. Run on a physical iPhone: force-terminate during graph load, relaunch into map-only Safe Mode, then explicitly retry.
3. Capture stage timings and externally observed device memory without personal route data.
4. Only then decide whether a separately flagged CSR prototype is justified. The JSON.gz path remains authoritative until route equivalence, snapping, restrictions, instructions, and device memory are independently established.
