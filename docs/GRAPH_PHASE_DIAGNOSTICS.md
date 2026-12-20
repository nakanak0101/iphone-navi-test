# Routing startup phase diagnostics candidate

Date: 2026-12-20
Status: isolated Draft candidate; diagnostics are disabled unless explicitly enabled in the page URL.

## Exact reference package

Run #165, artifact \`iphone-navi-chiba-offline-package\`, run ID \`50584649410\`.
The Chiba routing payload is 77,317,862 compressed bytes and 937,708,008 decoded UTF-8 JSON bytes (12.128x expansion). It describes 1,945,188 nodes and 4,173,606 directed edges. These are file and graph-shape measurements, not Safari heap or process memory measurements.

A separate host-side streaming inflate of the exact Run #165 routing gzip was checked: compressed SHA-256 `24bc33521f53e19120ad0f4ba50aac8000592a4cf43b65d173f90fa8b770bb60`, inflated byte count 937,708,008 (exactly matching the build report), elapsed 3.492s, process max RSS 170,760 KiB. The harness streamed 1MiB chunks and discarded them; it did not materialize one 937MB JavaScript string, call JSON.parse, or build the graph. This is only a host integrity/throughput reference, not a Safari baseline.

## What the patch records

Add \`?naviMemoryDiagnostics=1\` to the app URL to enable local console records with prefix \`[NaviMemoryPhase]\`.
The records divide the routing startup into:
1. \`gzip-decode+utf8-text\`: compressed Blob size, decoded UTF-16 string length, elapsed time.
2. \`json-parse+text-release\`: JSON.parse elapsed time and a cleared source-string reference.
3. \`graph-conversion\`: \`toGraph(raw,{consume:true})\` elapsed time.
4. \`raw-reference-released\`: marker after the app clears its raw reference.

Each phase includes optional \`performance.memory\` JS-heap snapshots only when the browser exposes that non-standard API. The code does not force garbage collection, allocate large diagnostic arrays, or treat JS heap as total WebKit process memory.

## Interpretation and limitations

- Phase timing is useful for identifying where startup time is spent.
- A heap snapshot at phase boundaries is not a high-water mark; an allocation peak may occur between samples.
- Safari may not expose \`performance.memory\`; null is an expected result.
- Clearing \`routingText\` and \`raw\` references is not proof that backing memory is reclaimed immediately.
- Node/Linux measurements, Safari JavaScript heap and iOS WebKit process memory must remain separate metrics.
- Do not claim that graph-conversion memory improved until the same Run #165 artifact is tested before and after on the same physical iPhone/Safari version, with repeat runs and the same device state.

## Baseline protection

The candidate only adds opt-in diagnostics and an explicit JSON text reference release at an already existing parse/convert boundary. It does not modify schemaVersion 3, routing graph semantics, directed edges, access filtering, road eligibility, POI data, IndexedDB schema, CSR defaults, MapLibre or PMTiles.
No merge, deploy, public preview or production switch is part of this PR.
