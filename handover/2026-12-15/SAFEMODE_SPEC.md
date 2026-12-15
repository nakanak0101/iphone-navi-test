# Offline graph startup recovery / Safe Mode specification

**Status:** proposal only; not implemented in production runtime.  
**Scope:** recover from interrupted or failed offline routing-graph startup without deleting the installed package or entering an automatic reload loop.

## 1. Problem

The Chiba routing asset is a large JSON.gz payload. A failure during asset retrieval, decompression, JSON parsing, graph conversion, or index preparation can leave Safari repeatedly attempting the same expensive startup path. A generic catch handler must not silently start a demo route or retry the same graph load.

## 2. Required behavior

1. Keep the application shell and map UI available when possible, but do not start route calculation until the graph is ready.
2. Record a small, non-personal boot-attempt marker immediately before the expensive routing-graph load begins.
3. Clear that marker only after decompression, JSON parsing, graph conversion, and required index setup have completed successfully.
4. If a later app start finds an unfinished marker, enter Safe Mode: do not automatically load the routing graph again.
5. Safe Mode must present a clear status and one explicit **Retry graph load** action. No automatic refresh, recursive retry, or demo route fallback.
6. A failed or interrupted load must not delete the installed region package, manifest, PMTiles file, or valid cached assets.
7. Preserve schemaVersion 3 JSON.gz as the production loading path. Do not switch the default loader to NAVICSR1.

## 3. Boot marker

Use a namespaced, versioned key such as `iphone-navi:graph-boot:v1`. Store only:
- marker schema version;
- application/package build identifier;
- region identifier;
- phase label (for example `fetch`, `decompress`, `parse`, `convert`, `index`);
- attempt timestamp.

Do not store GPS coordinates, heading, current address, destination, search text, route geometry, POI contents, or road identifiers.

The marker is a conservative interruption detector, not proof that the previous run crashed. Safari background suspension or an unexpected page lifecycle transition may also leave it behind. The UI should therefore say that the previous graph load did not record successful completion, not claim that a crash definitely occurred.

## 4. State transitions

| State | Entry condition | Behavior |
|---|---|---|
| Normal boot | No unfinished marker | Continue ordinary startup |
| Graph loading | User started load; marker written | Load the existing JSON.gz asset |
| Ready | Graph and required indexes completed | Clear marker; enable route calculation |
| Safe Mode | An unfinished marker is found on a new app start | Keep shell available; do not auto-load graph |
| Retry requested | User taps Retry graph load | Start one new attempt and update marker |
| Failed | A load phase throws or returns invalid data | Keep marker; show phase and manual retry |
| Ready after retry | All required phases complete | Clear marker and enable route calculation |

A stale marker for a different region/build must be handled explicitly; it must not trigger deletion of user data. The implementation should document whether it is shown as Safe Mode or replaced only after the user requests a new attempt.

## 5. Failure handling

- Fetch failure: retain the existing installed package and show an asset-read error.
- Decompression failure: do not continue to JSON parsing.
- JSON parse/schema failure: reject the graph and keep the marker.
- Graph conversion/index failure: do not expose a partially built graph to navigation.
- Any failure: do not call a demo route, do not silently switch region, and do not automatically repeat the load.

## 6. Tests required before implementation is accepted

Use deterministic tests with a mocked storage layer and injected failure points:
1. First boot with no marker follows the normal load path.
2. Failure at each phase leaves the marker and prevents route activation.
3. A subsequent boot with an unfinished marker enters Safe Mode without calling the graph loader.
4. Safe Mode does not delete package or region data.
5. Retry occurs only after the explicit user action and starts exactly one attempt.
6. Successful retry clears the marker and enables route calculation.
7. Invalid/stale marker data is handled conservatively.
8. No failure path calls a demo route or causes an automatic reload loop.
9. Existing schemaVersion 3 JSON.gz compatibility tests continue to pass.

## 7. Measurement and privacy

Record phase durations and build/region identifiers only. Keep instrumentation non-blocking and best-effort. Do not treat `performance.memory` as total WebKit process memory; Safari device testing is still required for actual process-memory and crash behavior.

## 8. Acceptance gate

Safe Mode is not complete until the state-machine tests above pass against the actual production loader, the current package remains intact after injected failures, and a real iPhone Safari test confirms that a second launch can recover without repeating a failed graph load automatically.

**This document is a design specification only. No production code, deployed preview, or iPhone hardware validation is included.**
