# Navigation UX simulation plan and deterministic contracts

Status: implementation-independent test specification. This document does not claim that GPS track recording or orientation control is implemented in the PWA.

## Scope
Prepare independently testable primitives for:
1. North-up / heading-up orientation selection.
2. GPS track point filtering and segment gap handling.
3. Track distance calculation.
4. GPX export/import round trips.
5. IndexedDB repository behavior and failure recovery.

The current V1.6.1 app archive is the production baseline. Do not patch its map controller or storage adapter until the exact source files and call sites are inspected.

## A. Orientation state contract

State fields:
- mode: north-up | heading-up | course-up
- follow: true | false
- userRotationOverride: true | false
- bearingDeg: normalized [0, 360)

Rules:
- north-up always yields map bearing 0 regardless of compass/GPS course.
- heading-up uses a fresh, reliable device heading only.
- course-up uses GPS course only when moving above a configurable minimum speed and horizontal accuracy is acceptable.
- while stationary or while heading/course is stale or low-confidence, keep the last trusted bearing or fall back to north-up per the explicit product setting; never inject noisy stationary course.
- manual map rotation disables automatic camera rotation until the user explicitly re-enables follow.
- follow and orientation are independent settings. Re-centering must not silently change the orientation mode.

Deterministic tests:
1. normalize 360 -> 0, -1 -> 359, 721 -> 1.
2. shortest-arc smoothing across 359 -> 0 and 1 -> 359.
3. reject NaN, Infinity, stale samples, and out-of-range values.
4. north-up remains 0 under all heading/course samples.
5. course-up rejects stationary, slow, inaccurate and stale fixes.
6. manual rotation suppresses automatic rotation until explicit resume.
7. recenter changes camera center only and retains mode.

## B. Track point contract

Required fields:
- timestampMs: finite UTC epoch milliseconds, strictly increasing within a segment
- latitude: finite [-90, 90]
- longitude: finite [-180, 180]
- accuracyM: finite and >= 0
- segmentId: stable integer/string segment identifier

Optional fields:
- altitudeM, altitudeAccuracyM, speedMps, courseDeg

Filtering rules:
- reject malformed coordinates, invalid timestamps, negative/non-finite accuracy.
- reject stale/out-of-order points within a segment; define a separate explicit policy for clock rollback.
- do not blindly reject a point solely because accuracy is degraded: retain diagnostic metadata and apply a documented maximum-accuracy policy to drawing/distance calculations.
- detect implausible jumps using elapsed time, reported accuracy and configurable speed envelope; mark as suspect rather than deleting silently.
- after permission loss, long gaps, page suspension/resume or explicit pause, start a new segment. Never draw a straight line across an unobserved interval.
- accumulate distance only between accepted consecutive points in the same segment.

Deterministic tests:
1. coordinate edges: (-90,-180), (90,180), reject beyond bounds.
2. reject null/undefined/NaN/Infinity and malformed timestamps.
3. duplicate and decreasing timestamps are handled deterministically.
4. same-segment points add geodesic distance.
5. different-segment points do not add bridge distance.
6. a multi-hour gap starts a new segment.
7. GPS jump is flagged; it does not create an implausible route spur.
8. pause/resume and permission loss always create a gap boundary.
9. longitude wrap near +/-180 is calculated using shortest geodesic path.

## C. Distance contract

Use a documented geodesic calculation (e.g. haversine on a mean Earth radius) with:
- longitude delta wrapped to [-pi, pi]
- no distance between separate segments
- finite, non-negative output only

Tests:
- zero distance for identical points.
- symmetry A->B equals B->A within tolerance.
- known short baseline fixtures within an explicit meter tolerance.
- antimeridian crossing uses the short path.
- invalid inputs fail closed.

## D. GPX contract

Export:
- GPX 1.1 document.
- one <trkseg> per continuous recorded segment.
- <trkpt lat="..." lon="..."><time>ISO-8601 UTC</time> and optional <ele>.
- XML escaping for track names and notes.
- deterministic timestamps and decimal formatting; no NaN/Infinity.

Import:
- validate XML structure and coordinate ranges.
- preserve segment boundaries and timestamps.
- reject malformed XML, oversized payloads and unsupported entity declarations; disable external entity resolution.
- do not connect separate <trkseg> elements.
- round-trip test coordinates/time/segments with documented numeric tolerances.

## E. IndexedDB repository contract

Logical stores:
- tracks: metadata keyed by trackId
- trackPoints: records keyed by [trackId, segmentId, sequence]
- settings: optional per-user orientation preferences

Rules:
- append points in bounded batches and transactions.
- metadata pointCount/distance/endTime must commit consistently with point data.
- aborted transaction cannot leave metadata claiming points were persisted.
- schema version upgrades must preserve older tracks.
- quota exceeded / unavailable IndexedDB / transaction abort must surface a user-visible recording error and preserve recoverable prior data.
- never store tracks in Service Worker Cache Storage.
- no network endpoint or automatic telemetry for track data.

Tests:
1. create/append/read/list/delete track.
2. atomic batch failure rolls back point rows and metadata counters.
3. upgrade from prior schema preserves contents.
4. quota/abort/unavailable errors are surfaced.
5. concurrent append serialization preserves sequence order.
6. export works from persisted data while offline.
7. deleting one track leaves others untouched.

## F. iOS Safari lifecycle acceptance (real-device, not simulatable fully)

Test separately on actual iPhone:
- foreground walking/driving with screen on
- app switch and return
- display lock / screen off
- Safari tab suspension and reload
- force quit and relaunch
- airplane mode
- permission revoked during recording
- Low Power Mode
- storage pressure and browser data eviction

The app must display recording/interrupted state honestly. Do not claim uninterrupted background GPS recording unless a tested iOS execution model proves it.

## G. Feature isolation invariants

- Planned route and recorded track use separate GeoJSON sources and layer IDs.
- Track visibility changes cannot modify the route graph or route result.
- Recording off by default.
- No automatic upload.
- North-up mode never changes route guidance or route geometry.
- All behavior is additive and preserves V1.6.1 tests.

## H. Implementation gates

1. Extract and inspect the V1.6.1 ZIP source locally; identify exact map camera, location watch, IndexedDB and Service Worker files.
2. Add pure orientation and track-processing modules plus deterministic Node tests.
3. Run existing V1.6.1 regression tests unchanged.
4. Add UI integration only after exact app call sites and layer conventions are understood.
5. Run Chiba package build and validate downloaded artifact.
6. Complete real iPhone Safari lifecycle checks before claiming background or production readiness.

No Pages deployment, merge or PR readiness transition is permitted during this work.
