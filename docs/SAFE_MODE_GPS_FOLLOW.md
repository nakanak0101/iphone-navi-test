# Safe Mode GPS follow and locate behavior (PR-D)

Status: test-only candidate overlay based on the verified Run #169 PR-C diagnostics package.

## Before / After
- Before: MapLibre setGps() moved the camera to every GPS fix, including Safe Mode. The ◎ button toggled GPS on/off; pressing it while GPS was active stopped the watch rather than returning the map to the current location.
- After: setGps() keeps its historical default center=true for normal routing callers and accepts {center:false} to update only the GPS source/layers. Safe Mode uses center=true for only the first accepted GPS fix, then center=false for subsequent fixes. If the user starts a drag, pinch-zoom, rotate or pitch gesture before the first fix, automatic centering is suppressed.
- The ◎ button is now a locate action. When GPS is off, it starts the watch; the first Safe Mode fix centers once. When GPS is already running, it centers on the last received fix without stopping the watch.
- GPS stop is separated into the settings dialog button “GPSを停止”. The existing “案内終了” button retains its route-stop behavior.

## Camera API
- setGps(lon, lat, heading, speedMps, options) defaults to center=true; existing 4-argument normal-mode calls keep their previous camera behavior.
- centerOnGps({zoom}) moves to the last accepted GPS position and sets zoom to max(current zoom, requested zoom); default requested zoom is 14.
- hasUserInteractedWithMap() reports only a boolean; resetUserInteraction() starts a new locate session. No coordinates are exposed by these APIs.
- User-originated dragstart/zoomstart/rotatestart/pitchstart events are tracked only when the event contains originalEvent, so programmatic easeTo calls do not count as user gestures.

## Japanese UI states
- Button aria-label: “現在地へ移動”
- No first fix yet: “現在地を取得中です”
- Denied geolocation: “位置情報が許可されていません”
- Settings stop control: “GPSを停止”
- Watch status: “GPS測位中” / “GPS停止中”

## Tests
- Patcher contract, unknown-anchor rejection and idempotency.
- MapLibre VM test: old default centering, center:false without camera movement, centerOnGps zoom=max(current,14), user drag/pinch recognition.
- App VM test: first Safe Mode fix centers once, second fix does not, pan before first fix suppresses center, normal regional path keeps its four-argument setGps() call.
- Locate-control VM test: pressing ◎ while active never calls GPS.stop(); settings stop action does; wait/permission errors use Japanese text.
- PR-C GPS diagnostics tests re-run unchanged.
- BUILD_ID/build-info regenerated and final extracted ZIP verified.

## Not verified
Native iPhone Safari gesture event payloads, physical first-fix camera positioning, map pan/pinch behavior, and GPS permission state remain real-device checks. Host VM tests do not prove actual iOS behavior. No iPhone screen pixels or physical sensor were simulated.

SchemaVersion 3 JSON.gz, IndexedDB stores/keys, Safe Mode, MapLibre/PMTiles, route graph/policy, and normal navigation routing behavior are unchanged. No Pages/Firebase deployment.
