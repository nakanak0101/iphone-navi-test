# Offline graph startup recovery / Safe Mode specification

**Status:** implemented as an isolated runtime patcher and validated against the extracted V1.6.1 source in CI. It is not yet part of a released/deployed Chiba package, and it has not been tested on iPhone Safari hardware.  
**Scope:** recover from interrupted or failed offline routing-graph startup without deleting the installed package or entering an automatic reload loop.

## 1. Problem

The Chiba routing asset is a large JSON.gz payload. A failure during asset retrieval, decompression, JSON parsing, graph conversion, or index preparation can leave Safari repeatedly attempting the same expensive startup path. The previous generic catch handler could fall through to the demo route, obscuring the failed offline-graph startup.

## 2. Implemented behavior

The patcher `tools/apply_safe_mode_patch.py` modifies the extracted app runtime and adds a hidden Retry button inside Settings.

1. Writes a small localStorage marker before the expensive routing-graph load.
2. Updates the marker through `fetch`, `decompress`, `parse`, `convert`, `poi`, `addresses`, and `tiles` phases.
3. Clears the marker only after the graph, POI/address data and map-tile initialization attempt complete.
4. If a later app start finds an unfinished or invalid marker, enters Safe Mode and does not automatically reload the graph.
5. Safe Mode disables route and demo buttons and exposes one explicit **Retry saved road data** button in Settings.
6. The route handler refuses to calculate routes while Safe Mode is active.
7. A failure during automatic startup or a user-triggered region load leaves the marker in place and does not fall through to a demo route.
8. If localStorage cannot be read or written, the app fails closed rather than starting the large graph load without a persistent interruption marker.

A successful explicit retry clears the marker and re-enables route/demo controls. A failed retry leaves Safe Mode active.

## 3. Boot marker

Key: `iphone-navi:graph-boot:v1`.

Stored fields:
- `schemaVersion`;
- `region`;
- `buildId` (best-effort value from `document.documentElement.dataset.buildId`, otherwise `unknown`);
- `phase`;
- `attemptedAt`.

No GPS coordinates, heading, current address, destination, search text, route geometry, POI contents, or road identifiers are stored.

The marker is a conservative interruption detector, not proof that the previous run crashed. Safari background suspension or an unexpected page lifecycle transition may also leave it behind.

## 4. Current phase transitions

| Phase | Meaning |
|---|---|
| `fetch` | Retrieve the installed routing asset from IndexedDB |
| `decompress` | Decode the gzip payload |
| `parse` | Parse the schemaVersion 3 JSON |
| `convert` | Convert the raw graph and build its spatial indexes |
| `poi` | Load the POI asset |
| `addresses` | Load the address asset |
| `tiles` | Attempt local MapLibre/PMTiles initialization or fallback |

A stale or malformed marker is handled conservatively as Safe Mode. It is not used as a reason to delete or replace installed user data. A manual retry starts a new marker for the selected Chiba load.

## 5. Tests completed

The parallel runtime audit workflow has passed:
- synthetic boot state-machine tests for interrupted phases and explicit retry;
- Safe Mode patcher application against the actual V1.6.1 archive;
- patcher idempotency (second application makes no change);
- static checks that the startup failure path does not call the demo route;
- JavaScript syntax check of patched `app.js`;
- existing navigation regression tests.

The archive patcher test is not a full browser execution of the app loader. It verifies the exact source transformations and their idempotency. Real IndexedDB failure injection, app lifecycle interruption, and Safari hardware testing remain open.

## 6. Failure handling and data safety

- Fetch/decompression/parse/conversion failures retain the installed package and marker.
- Partially built graph state is not considered route-ready.
- No failure path automatically retries, refreshes the page, changes region, or deletes cached package assets.
- Safe Mode is local to this app origin and does not send diagnostic or personal data to a server.

## 7. Measurement and privacy

Phase durations are not yet persisted or exposed in the UI. When added, record only durations and non-personal build/region identifiers. Do not treat `performance.memory` as total WebKit process memory; Safari device testing is still required for actual process-memory and crash behavior.

## 8. Acceptance gate

Safe Mode patching and CI source checks pass, but the feature is not complete for release until:
1. injected browser-level failures verify marker retention and package integrity;
2. a real iPhone Safari test confirms a second launch does not automatically repeat a failed graph load;
3. a successful manual retry is verified to restore routing;
4. the exact Chiba package is rebuilt with this patch and its source manifest is recorded.

Preserve schemaVersion 3 JSON.gz as the production loading path. Do not switch the default loader to NAVICSR1.
