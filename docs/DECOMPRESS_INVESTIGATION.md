# iOS Safari decompression and JSON memory investigation (PR-F)

Status: standalone, manual-only diagnostic page added to a test candidate. The page is not linked from index.html and is never run during normal app startup.

## Why
The Run #169 Chiba routing payload is approximately 77.4 MB compressed and approximately 937.7 MB after gzip expansion. A previous iPhone test showed repeated incomplete startup at phase “decompress” followed by a white page/restart. A WebKit process termination is possible, but no JetsamEvent has been collected; the cause is not confirmed.

## Manual modes
Open decompress-memory-lab.html directly from the extracted test package. The page fetches only ./data/regions/chiba/chiba-routing.json.gz using cache:no-store. It never reads/writes IndexedDB and does not display route contents, coordinates, addresses, road names or search/destination strings. Optional URL flags such as ?exp=decompress-e1 select/highlight a mode but do not auto-run it; the user must still press the corresponding button. BUILD_ID is read from the packaged js/build-id.js.

- E1: DecompressStream; count output bytes and discard each chunk immediately.
- E2: DecompressStream then Response.text(), approximating the current production gzip-to-string path.
- E3: DecompressStream + incremental TextDecoder with string concatenation.
- E4: DecompressStream and retain output chunks as Blob parts; no string decode or JSON parse.
- E5: Native text conversion followed by JSON.parse. Reports only node and directed-edge counts; it does not invoke NaviOSMGraph.toGraph().

Each mode performs a fresh fetch and is strictly manual. E2–E5 display a risk confirmation. E1 should be run first. Avoid running a high-retention mode repeatedly in the same Safari session; if Safari exits, do not immediately retry the same mode.

## Reported fields
Mode, compressed bytes when Content-Length is present, expanded bytes, elapsed milliseconds, parse milliseconds (E5), text character count (E2/E3/E5), Blob bytes (E4), node/edge counts (E5), and performance.memory heap before/after/delta only when the browser exposes that non-standard metric.

The page reports no heap metric on browsers without performance.memory. That API is only a JS heap estimate; it is not WebKit process RSS, GPU/native memory, Blob memory or peak process memory. Progress updates every 32 MiB are expanded-byte progress, not memory measurements. Each checkpoint persists only mode enum, expanded bytes, BUILD_ID, update time and completion boolean under iphone-navi:decompress-experiment:v1. If a valid app graph-boot marker already exists, the same numeric checkpoint is appended under its decompressExperiment field. No coordinates, road records, search terms or route content are stored. The lab displays the previous checkpoint after reopening; when the app sees an interrupted graph-boot marker it displays a constrained numeric summary.

## Device data to collect
Record the iPhone model, iOS version, Safari/PWA context, installed region version, selected experiment, elapsed time, last displayed expanded-byte checkpoint, whether the page remained responsive, and whether Safari/WebContent exited. Keep all coordinates and route data out of the record.

If a white screen/process exit occurs, inspect Settings → Privacy & Security → Analytics & Improvements → Analytics Data and preserve the relevant JetsamEvent record for `com.apple.WebKit.WebContent`. Record the termination reason and process memory fields; do not infer OOM merely from a white screen. A Mac Safari Web Inspector memory timeline can provide a separate JS heap/renderer observation.

## Expected comparison (not a conclusion)
- E1 succeeds, E2 fails: text materialization/retention is a candidate pressure point.
- E1 succeeds, E2 succeeds, E5 fails: JSON.parse/object creation is a candidate pressure point.
- E1 fails: gzip expansion/stream handling itself may be too costly, or there may be a separate WebKit issue.
- E4 compared with E1 helps assess the cost of retaining decompressed byte chunks without creating a JS string.

The thresholds above are diagnostic heuristics only. Conclusions require repeatable device evidence and, ideally, JetsamEvent or Web Inspector measurements. No experiment result has been assumed or filled in.

## Tests
- tests/decompress-memory-lab.test.js: synthetic gzip fixture runs E1–E5 and checks equal expanded byte counts, text length, Blob length, JSON node/edge counts, 32 MiB checkpoint persistence, BUILD_ID capture and graph-boot marker extension.
- tests/test_decompress_checkpoint_patch.py: verifies the app renders only an allow-listed mode, numeric expanded-byte count and short BUILD_ID from a prior marker; patch application is idempotent.
- Candidate is based on the verified Run #169 PR-D2 GPS state-machine package. The standalone page is packaged under the root path but is not linked from index.html or wired into normal navigation. The production decompress algorithm and default startup path are unchanged.
- ZIP integrity and fresh-extraction final-package verification are required.

## Not verified
No physical iPhone measurement, JetsamEvent, Safari memory peak, or real Chiba E1–E5 result is claimed by CI. The experiment page itself may terminate Safari in E2–E5 because its purpose is to compare high-memory stages.

SchemaVersion 3 JSON.gz, production JSON routing graph, CSR default, MapLibre/PMTiles, IndexedDB records and normal startup are unchanged. No Pages/Firebase deploy.
