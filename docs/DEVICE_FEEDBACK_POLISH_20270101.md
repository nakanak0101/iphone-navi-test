# iPhone NAVI physical-device feedback polish — 2027-01-01

Status: isolated Draft test candidate only. Not merged or deployed. Physical iPhone validation remains required.

## Changes
- GPS camera follow still updates center and reliable heading/bearing, but no longer writes `camera.pitch`. A manually selected pitch remains in force during GPS fixes. Explicit 2D/3D mode selection still applies its existing preset.
- The Safe Mode notice is moved from `.bottom-panel` into `.topbar`, over the iPhone NAVI title. Existing element IDs, hidden state, message, and retry/settings action flow are retained. Details open below the compact header pill.
- The visible GPS marker is interpolated between plausible consecutive accepted fixes via `requestAnimationFrame`, smoothstep easing, and a roughly 30 fps source-write cap. Duration is bounded to 160–450 ms; movement below 0.6 m, above 120 m, or after gaps beyond 5 seconds snaps instead. Current authoritative GPS fix, GPS filter, route calculations, and diagnostics target are not changed.

## Scope
Only `js/maplibre-adapter.js`, `index.html`, and `css/navi.css` in the built app package change. No JSON.gz, CSR, graph, route engine, IndexedDB, Service Worker, storage, or saved iPhone data is modified. Candidate is derived/test-only; deployment must remain blocked.

## Automated validation
Node VM tests cover pitch preservation, heading/bearing updates, marker interpolation and cancellation of stale animation, and explicit 3D pitch. Python tests cover header relocation, preserved IDs, CSS overlay rules, and patch idempotency. CI checks are simulations, not physical iPhone validation.

## Required physical test
On iPhone Safari, check heading-follow ON/OFF, manual pitch while moving, explicit 2D/3D switching, smooth marker motion at walking and road speeds, stop/resume and GPS gaps, Safe Mode details/retry reachability, portrait/landscape, and map-control obstruction. Do not delete stored data during the test.
