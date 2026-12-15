## 2A. In-app stage diagnostics for the iPhone test build

The existing functional route, map, storage and offline checks remain the authority. This diagnostic layer is additive: it records stage durations and payload/count metadata without changing the graph format, route decisions, cache policy, or startup order.

Record the following milestones with a monotonic clock:
- regional Blob obtained from IndexedDB;
- gzip decompression completed (decoded UTF-8 byte count and text length);
- JSON parsing completed;
- graph conversion completed (node, directed-edge and restriction counts);
- POI/address indexes ready;
- MapLibre `load` event and first locally-backed PMTiles render;
- first GPS snap and first route completion.

Every record must identify the build SHA / run identifier, region, stage, elapsed milliseconds and input/output byte counts where available. Do not log user coordinates, addresses, GPS tracks, or other personal route data. Diagnostic writes must be best-effort: a failed diagnostics write must never block navigation. Do not use `performance.memory` as a substitute for WebKit process peak memory; report it only as JS-heap telemetry when available.

When timing boundaries cannot be established from an inspected production call site, leave the stage uninstrumented rather than guessing or changing the call order.
