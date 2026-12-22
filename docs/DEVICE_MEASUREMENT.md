# iPhone device measurement log

## Pre-fix Run #169 observation (2026-12-22)

Device identifier from client environment: iPhone14,5; iOS 27.2.1; Safari. Exact hardware marketing name is not separately confirmed here.

| Test | Observed result |
|---|---|
| Local package | Run #169 offline package, served from a-Shell at 127.0.0.1:8000 |
| Shell requests | /js/app.js, /js/map.js and stage-diagnostics returned HTTP 200 |
| Catalog | /data/catalog.json returned HTTP 200 twice |
| Routing gzip request | /data/regions/chiba/chiba-routing.json.gz returned HTTP 200; full body receipt / IndexedDB commit were not proven by this log alone |
| GPS permission | Prompt displayed; user allowed |
| GPS fix | UI displayed GPS測位中・平滑化済み・精度 9m and iOS location-use indicator |
| Current-location marker | No distinct live current-location marker visible in screenshot |
| Safe Mode | UI displayed previous incomplete load phase (decompress); exact persisted phase and actual failing stage need fresh post-fix capture |
| a-Shell background lifecycle | Unverified; app switching occurred but server continuity while suspended was not isolated |
| Layout | User observed the map viewport as too small relative to controls; no DOM pixel measurement captured |

## Deterministic host-side defect reproductions

- The exact Run #169 app.js fails the Proxy-stub regional-load test with Cannot read properties of null (reading 'metadata'); PR #66 carries the isolated fix.
- The Safe Mode 3D flag ReferenceError and GPS renderer mismatch are covered by PR #63.
- The corrupted Safe Mode legend and unavailable CSR hint are covered by PR #67.

These are source/CI observations, not native iPhone post-fix proof.

## Post-fix iPhone test (not yet measured)

Record after using the combined candidate package:
- Device / iOS:
- Candidate artifact ID and ZIP SHA-256:
- Safari URL / a-Shell server version:
- GPS permission and precision:
- Current-location marker visible:
- Marker movement after location update:
- Regional load phase: fetch / decompress / parse / convert / POI / addresses / tiles / ready:
- Routing load success:
- MapLibre/PMTiles visual result:
- a-Shell behavior after app switch and screen lock:
- Offline reload after closing/reopening Safari:
- Memory / crash evidence (only measurements actually collected):
- Screenshots / logs:
