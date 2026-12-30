# Safe Mode continuous GPS camera follow

## What the 2026-12-30 device recordings showed
- The device diagnostics reported GPS acquisition OK, 10 callbacks, 6 m accuracy, 8 accepted / 2 rejected samples, marker drawing OK, MapLibre ready, and markerOnScreen true at the recorded diagnostic instant.
- This establishes that GPS callbacks and marker rendering were working at that moment. It does not establish that the camera continued following between callbacks.
- The existing Safe Mode code centered the camera only on the first accepted GPS fix. Later fixes updated the marker with \`center:false\`. The separate “進行方向 ON” control changes map bearing based on GPS heading; it is not the location-follow control.
- The first recording shows the marker moving around the viewport and briefly nearing/clipping the upper map boundary while the map continues to rotate. This is consistent with marker updates without camera recentering.

## Before / After
- Before: Safe Mode set \`safeModeFirstGpsFixPending\` at watch start; the first accepted fix called \`setGps(...,{center:true})\`, then all subsequent accepted fixes called \`setGps(...,{center:false})\`.
- After: Safe Mode uses \`safeModeGpsFollowEnabled\`. Every accepted GPS fix centers the map while follow is enabled and the user has not manually interacted with the map.
- A user-originated drag/zoom/rotate/pitch gesture pauses camera following. Marker and heading updates continue, but the map center is not forced back.
- Pressing ◎ in Safe Mode clears the interaction pause, centers on the latest GPS position, and resumes following subsequent fixes. If no fix has arrived yet, it resumes the follow policy and waits for the first usable position.
- Explicit GPS stop, permission denial, terminal GPS start/error failure turns camera follow OFF. Watchdog restarts preserve the existing follow/pause state.
- Normal regional graph mode continues to use the existing four-argument setGps call; normal routing behavior is unchanged.
- “進行方向 ON/OFF” remains a separate heading-rotation setting.

## Diagnostics
MapLibre read-only diagnostics adds \`cameraFollow=off|following|paused\`. It contains no coordinates or free-form location data. The enum is validated by the stage diagnostics allow-list.

## Tests
- \`tests/app-safe-mode-camera-follow.test.js\`: first and subsequent Safe Mode fixes center while following; user map gesture pauses; ◎ resumes; stop and permission denial disable follow; normal regional branch retains its existing call signature.
- \`tests/test_safe_mode_gps_camera_follow_patch.py\`: exact patch contracts, diagnostics allow-list, idempotency and fail-closed partial migration.
- Updated existing regressions: \`app-safe-mode-locate.test.js\`, \`app-gps-probe-branch.test.js\`, \`maplibre-gps-diagnostics.test.js\`, \`gps-diagnostics-probe.test.js\`, plus Safe Mode MapLibre GPS follow tests.
- CI checks JS syntax, BUILD_ID/build-info regeneration and final extracted ZIP integrity.

## Not verified
The CI uses fake Geolocation/MapLibre events and does not claim physical iPhone follow verification. The updated package still requires a fresh real-device test: move without touching the map; confirm the marker stays in the map's intended follow position; drag the map and confirm follow pauses; press ◎ and confirm recentering and continuous follow resume. Actual iOS Safari GPS cadence and camera animation remain device-only.

SchemaVersion 3 JSON.gz, IndexedDB layout/data, Safe Mode, MapLibre/PMTiles and production routing are preserved. Draft only; no Pages/Firebase deployment.
