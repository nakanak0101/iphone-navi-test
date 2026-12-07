# iPhone Safari field-test plan — offline NAVI

Status: execution checklist. No real-device pass is claimed until each test is run on the named iPhone and iOS build.

## Device matrix

| Device | Role | Required runs |
|---|---|---|
| iPhone XR | Low-memory / compatibility target | All P0 tests, then P1 tests |
| Newer iPhone (record exact model) | Comparison target | All P0 and P1 tests |

For each run, record iOS version, Safari version, app launch method (Safari tab / Home Screen web app), package version, package manifest hash, available storage estimate, Low Power Mode, and whether the device is online or in Airplane Mode.

## P0 — startup, offline persistence and routing

1. Install the exact package artifact whose GitHub SHA-256 was verified. Do not use a Pages deployment; use the approved test URL/package workflow.
2. Download Chiba data once while online. Record download size, duration, completion state, and the installed package version.
3. Enable Airplane Mode and fully terminate Safari / the Home Screen web app.
4. Relaunch and confirm the saved-region restore succeeds without a catalog/network request.
5. Capture `[NAVI_STARTUP]` console timings for routing Blob read, gzip decompression, JSON parse, graph conversion, POI/address reads and parses, PMTiles initialization, and navigation-ready.
6. Record whether `performance.memory` is exposed. If present, label it JS heap only. Never interpret it as WebKit process RSS or peak memory.
7. Search Japanese POI names, aliases/readings, postal codes and addresses while offline.
8. Calculate a short route and a longer route. Confirm route endpoints, distance/ETA and turn instructions.
9. Exercise barrier avoidance, one-way roads, supported via-node turn restrictions, grade-separated roads, no-route behavior and a detour. Compare with known fixture expectations; never assume unsupported restrictions are honored.
10. Confirm the PMTiles map renders from local storage with network disabled. Inspect map tile/glyph/sprite requests and verify no missing online dependency.

## P0 — GPS and camera behavior

1. Grant location permission only after pressing the location control.
2. Confirm a valid GPS fix updates the current position and accuracy display.
3. Walk/drive a known short segment and compare map-matched position to the road; note GPS accuracy and visible snap offset.
4. Stop moving and observe whether the course-up camera remains stable. Record any stationary rotation/jitter.
5. Move above the current 1.5 m/s course threshold and verify the existing `進行方向` toggle rotates the map. Verify OFF returns north-up.
6. Verify 2D/3D switching, recentering and manual map gestures do not corrupt route geometry or route guidance.
7. Revoke location permission and repeat start/stop. Confirm errors are visible and stale callbacks do not move the marker after stop/restart.
8. Repeat after screen lock, app switch, Safari tab suspension, force quit and relaunch. Record interruptions; do not claim continuous background GPS capture.

## P1 — storage and lifecycle stress

- Restart while offline several times; verify package remains installed.
- Switch apps during map rendering and route calculation; return and inspect responsiveness.
- Test Low Power Mode and sustained screen-on navigation; record battery impact and thermal behavior.
- Test with low remaining device storage; note Safari eviction or quota failures without deleting the old installed generation.
- Cancel a regional download and retry; verify no partially installed package becomes active.
- Explicitly clear Safari website data only as a destructive recovery test; record that local region data is lost.

## P2 — features not yet integrated

The following are design/simulation contracts only and must not be marked as passed or production-ready until implemented and tested:
- GPS track recording and IndexedDB track repository
- GPX 1.1 import/export in the PWA
- compass-based heading mode separate from GPS course-up
- via-way and conditional turn restrictions
- vehicle height/width/length/weight profile restrictions
- production NAVICSR1 routing or chunked routing

## Result template

For every test record:

- Device / iOS / Safari:
- App launch mode:
- Package SHA-256 / manifest version:
- Network state:
- Test ID and steps:
- Expected result:
- Actual result:
- Console errors / `[NAVI_STARTUP]` timings:
- GPS accuracy / route details where applicable:
- Pass / Fail / Blocked:
- Evidence (screen recording, console export, screenshot):

A host-side CI pass, simulated contract pass, or downloaded ZIP integrity check is not a substitute for a real iPhone Safari result.
