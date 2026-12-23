# GPS / marker / build / boot diagnostics (PR-C)

Status: test-only overlay on the verified Run #169 combined runtime candidate. No deploy.

## Before / After
- Before: performance diagnostics measured operation timings only. GPS acquisition, Safe Mode branch, MapLibre GPS source/layers, on-screen position, rendered feature, Service Worker build identity and graph boot phase were not independently observable.
- After: the panel reports GPS acquisition and marker rendering as separate decisions. The UI and copy output are generated only from a strict, typed allow-list.

## Whitelisted fields
- GPS: callback/accepted/rejected counters, rounded sample age and accuracy, geolocation error code 1/2/3/null, permission enum, branch enum.
- Map: ready/visibility/source/layer flags, integer age, on-screen/rendered booleans, distance bucket, zoom rounded to 0.1, follow-heading boolean.
- Build: runtime/package/SW build IDs restricted to 12 lowercase hex characters, cache name restricted to the generated app-shell format, controller and consistency booleans.
- Boot: a fixed phase enum, failure count and startup kind enum.

Coordinates, raw GPS objects, addresses, search strings, destination names, route names and free-form error messages are not stored in the diagnostic probes or copied output.

## Marker decision
- GPS acquisition OK: callback count > 0 and accuracy is a finite rounded integer.
- Marker display OK: MapLibre gps-point layer exists and queryRenderedFeatures at the projected GPS point returns at least one feature after the map becomes idle.
- The failure reason is a fixed enum: no-callback, branch-not-maplibre, map-not-ready, layer-missing, off-screen, not-rendered.

## Tests
- Probe schema rejects coordinate-like decimal values, arbitrary strings and unknown fields.
- Production app handler reports the Safe Mode MapLibre branch and accepted/rejected counters without recording coordinates.
- Production MapLibre adapter reports layer/source presence, on-screen state and queryRenderedFeatures state while returning no coordinates.
- Patch is applied twice to the PR #71 combined Run #169 candidate; second pass must be byte-identical.
- Build-ID generation and final extracted-ZIP verifier from PR-B / PR-B2 are run after diagnostics changes.

## Not verified
Physical iPhone Safari GPS permission state, actual GPS marker pixels, real MapLibre idle timing, real SW controller/build matching, background lifecycle and Jetsam remain device-only tests. Host VM tests do not claim real-device verification.

SchemaVersion 3 JSON.gz, IndexedDB stores/keys, routing policy, CSR default and normal navigation routing behavior are unchanged.