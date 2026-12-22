# Safe Mode GPS marker and recovery fix candidate

Status: isolated patch candidate; not yet integrated into the release build.

## Exact Run #169 package observations

The Run #169 package was extracted locally and the shipped source inspected.

1. `js/app.js` declares the setting as `buildings3d`, and the normal region load calls `NaviMapLibre.setBuildingsEnabled(buildings3d)`.
2. The map-only Safe Mode recovery path instead calls `NaviMapLibre.setBuildingsEnabled(building3d)`. This singular identifier is undefined and matches the iPhone Safari error shown on 2026-12-22: `Can't find variable: building3d`.
3. `handleGpsPosition()` branches on `graph.region` to choose a renderer. In Safe Mode the routing graph remains the demo graph (no `graph.region`), while the map-only recovery can still have a ready MapLibre basemap. The old no-region branch sends the GPS point only to `NaviMap.setPosition()`, i.e. the 2D canvas renderer, rather than the visible MapLibre map.

This explains the observed combination: GPS is allowed and the status line reports a live fix with 9 m accuracy, yet no distinct live marker appears on the visible MapLibre basemap.

## Candidate changes

- Correct the map-only recovery typo to `buildings3d`.
- Choose the GPS rendering target from the renderer that is actually ready, independently of whether a routing graph is loaded:
  - If MapLibre is ready, call `NaviMapLibre.setGps(lon, lat, heading, speed)`.
  - Otherwise preserve the existing `NaviMap.setPosition(position)` 2D fallback.
- Do not change GPS permissions, filtering, route matching, graph loading, routing semantics, schemaVersion 3 or map camera-follow policy.

The MapLibre adapter's existing `setGps()` uses a GeoJSON Point with coordinates `[lon, lat]`, creates a visible circle layer and recenters the map. This patch reuses that existing path; it does not add a new GPS layer.

## Verification

- Python patcher tests: exact replacement, idempotency and fail-closed unknown-source handling.
- Node integration-style test extracts the production `handleGpsPosition()` function and runs it with stubbed renderer readiness:
  - no routing graph + ready MapLibre -> GPS is sent to MapLibre, not canvas;
  - MapLibre unavailable -> GPS continues to use canvas fallback.
- CI downloads the exact Run #169 package artifact and runs the patcher twice, syntax checks and tests against its `js/app.js`.

## Limitations

A passing CI run validates the source dispatch and patcher against the pinned package, not native iPhone Safari marker visibility. After producing a test package with this candidate, repeat on the iPhone: grant GPS permission, verify the 9 m-class fix, confirm the blue current-location marker appears on the MapLibre map, and check the marker moves after a location update. Keep real GPS coordinates out of logs and reports.

No production release, Pages/Firebase deployment or merge is performed by this candidate.
