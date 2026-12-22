# Safe Mode GPS diagnostics contract (test-first)

Status: specification and host-test contract only. This does not claim the browser panel is implemented or an iPhone has passed.

## Privacy boundary
Never log or display raw latitude/longitude, address, place name, search query, reverse-geocoded text, or full URL query parameters. Test coordinates are synthetic and must not be persisted.

## GPS acquisition
- Geolocation callback count.
- Elapsed milliseconds since last callback, using a monotonic clock.
- Last horizontal accuracy in metres.
- Filter accepted and rejected counts.
- Renderer branch, exactly one of region, maplibre, legacy, none.
- A fresh callback with no eligible renderer is none; zero callbacks indicates no fix has arrived.

## Map marker
- MapLibre ready boolean.
- #mapLibre hidden boolean.
- #mapCanvas computed visibility boolean.
- Presence booleans for GeoJSON source gps-point and layer gps-point.
- Elapsed milliseconds since last setGps call.
- map.project result as on-screen true/false only; never emit x/y.
- queryRenderedFeatures result as whether gps-point feature was returned.
- Approximate map-centre to last fix distance bucket only: <100m, <1km, <10km, 10km+.
- Never show exact distance or either coordinate.

Acquisition success and marker rendering success are independent. A fresh GPS callback with no rendered feature is not marker success.

## Build and lifecycle
- BUILD_ID embedded in the executing JS.
- Active Service Worker cache names from caches.keys().
- Controller presence boolean.
- Startup boot phase and retry/failure count, updated on transitions.
- Do not expose service-worker registration keys, storage keys, GPS coordinates, or persisted user data.

## Safe Mode camera-follow contract
- setGps(lon,lat,heading,speed,{center}); default center=true for existing callers.
- Safe Mode repeated fixes update the marker without repeatedly moving the camera.
- Only the first usable fix may center automatically.
- Existing ◎ action recenters on demand.
- Normal regional mode preserves existing follow behavior.
- User pan is never undone by the next Safe Mode GPS callback.

## Host-test acceptance
1. Accepted callback increments callback and accepted counters and records accuracy/branch.
2. Rejected callback increments rejected count without retaining a raw coordinate.
3. Safe Mode with ready MapLibre dispatches maplibre; source/layer and rendering are reported separately.
4. Safe Mode without MapLibre but with visible canvas dispatches legacy.
5. No eligible renderer yields none.
6. Off-screen projection and missing rendered feature are separate states.
7. Distance bucket exact boundaries: 100m, 1km, 10km.
8. Safe Mode subsequent fixes use center=false; first fix and ◎ recenter are distinct.
9. Normal mode preserves center=true.
10. Serialized diagnostics contain no coordinate/address/search fields.

## Physical iPhone Safari still required
Marker visibility/movement, native WebKit map.project/rendered-feature behavior, SW update timing, a-Shell lifecycle and process termination/Jetsam remain unverified by host tests.