# Navigation UX feature design: North-up and GPS track recording

Status: design and validation plan only. No app behavior is changed by this document.

## 1. North-up map orientation

### User behavior
- North-up: map bearing is fixed at 0 degrees; GPS course does not rotate the map.
- Heading-up: map bearing follows device heading when reliable compass data is available.
- Course-up fallback: when moving and compass heading is unavailable or unstable, use GPS course only above a configurable speed and accuracy threshold.
- Manual map rotation temporarily suspends follow mode; a visible recenter/follow control restores the selected orientation mode.
- Preserve current default behavior until existing map initialization and gesture behavior are inspected.

### Implementation constraints
- Separate camera follow mode from orientation mode. Do not couple 'follow my location' with 'rotate map'.
- Do not use GPS course while stationary; course is noisy at low speed.
- Normalize heading values to [0, 360), smooth across the 0/360 boundary, and reject stale or inaccurate samples.
- Respect browser/device orientation permission and secure-context requirements; permission prompts must follow explicit user gestures where required.
- Test wrap-around (359 -> 0), stale samples, poor accuracy, stationary drift, manual-rotation override and return-to-follow.

## 2. GPS track recording

### Data model
- Each point: UTC timestamp in epoch milliseconds, latitude, longitude, horizontal accuracy; optional altitude, altitude accuracy, speed and course.
- Segment ID / gap marker prevents drawing straight lines across GPS loss or app suspension.
- Track metadata: stable ID, name, start/end time, point count, distance, duration, schema version, recording state and optional note.

### Capture
- Start only after explicit user action using the Geolocation API watchPosition().
- Keep navigation positioning and track logging logically separate; share one watch stream only after lifecycle and filtering are tested.
- Filter invalid coordinates, impossible jumps, stale timestamps and poor-accuracy points; preserve reported accuracy.
- Never fabricate a connecting segment after location gap, permission loss, page suspension or resume.
- Surface paused/interrupted state; do not imply continuous capture when the browser suspended the app.

### Storage and display
- IndexedDB is preferred for append-only points and track metadata; avoid localStorage for large point series.
- Use bounded write batches, transactions, schema versioning and migration tests.
- Keep tracks outside Service Worker Cache Storage. They are user data, not app assets.
- Render as a separate GeoJSON LineString/MultiLineString source and layer, independent of planned route geometry.
- Support GPX export/import preserving timestamps and segment breaks; no automatic upload.
- Provide per-track and all-track deletion controls.

## 3. Privacy, battery and iOS limits
- Recording is opt-in and visibly indicated. Track points remain on-device by default.
- Safari/PWA execution may be suspended in background; uninterrupted background recording cannot be promised.
- Validate foreground, screen lock, app switch, force quit and resume on actual iPhones.
- Use adaptive sampling/distance thresholds, but expose the sampling policy and never silently reduce accuracy.

## 4. Proposed implementation sequence
1. Inspect V1.6.1 map controller, geolocation lifecycle, storage abstraction and map layers from the archive.
2. Add characterization tests for existing location follow and camera bearing behavior.
3. Add an independent orientation state abstraction; provide North-up without changing default behavior.
4. Add an IndexedDB track repository with deterministic tests.
5. Add opt-in recording with segment-gap and lifecycle handling.
6. Add separate track layers and GPX export/import.
7. Run legacy and new browser-mock regressions; rebuild Chiba package.
8. Validate on iPhone Safari: GPS accuracy, compass permission, battery, interrupted recording, airplane mode, force quit and relaunch.

## 5. Acceptance gates
- Existing planned route geometry and guidance remain unchanged.
- North-up keeps north at the top regardless of GPS course.
- Follow/recenter does not unexpectedly change orientation mode.
- Recording is off by default and never transmits location data.
- Points survive reload and airplane mode; interruptions are represented as gaps.
- GPX round-trip preserves coordinates, timestamps and segment boundaries.
- No claim of background continuity until validated on supported iPhone/iOS versions.
- No Pages deployment or merge before project acceptance gates pass.

## 6. Terminology
Interpreted 'nose-up' as 'North-up' (map north fixed at the top). If the intended feature is vehicle heading-up or a different arrow/HUD behavior, revise this design before implementation.

## 7. Implementation boundary and safe parallel preparation (2026-12-07)

The orientation/GPS/GPX/track-storage suites currently in this repository are deterministic contract simulations. They are not production modules and are not imported by the PWA. The design remains deliberately additive until the packaged V1.6.1 JavaScript source archive can be inspected locally and the real map, geolocation and IndexedDB integration points are characterized.

Safe work that can proceed independently of a fresh Chiba PBF:
- Keep the pure bearing normalization, sample validity and gap-aware track processing tests isolated from the live camera/GPS controller.
- Expand regression coverage for lifecycle transitions (permission loss, pause/resume, pagehide/pageshow, visibility change) with explicit gap markers; these tests must not imply continuous background GPS availability.
- Prepare performance timing points for region restore, decompression, JSON parse, graph conversion and POI/address load. Record timings and payload byte counts separately; any memory API field must be labelled JS heap only, never total iOS WebKit process memory.
- Retain the V1.6.1 production JSON router as authoritative. NAVICSR1 and chunked-graph experiments remain separate until complete routing semantics and device evidence exist.

Production map/UI integration, real IndexedDB schema migration, GPX browser parsing and iOS permission handling are blocked on source inspection and real-browser validation. Do not modify app startup, router, map camera or geolocation lifecycle merely from simulation contracts.

## 8. Isolated lifecycle and startup timing primitives (2026-12-07)

The experimental module `experiments/navigation-lifecycle.js` is intentionally not imported by the PWA. It provides:
- a small recording lifecycle state machine with explicit interruption reasons and a new segment boundary on pause/interruption;
- optional browser event binding for `pagehide` and `visibilitychange`, which marks a discontinuity rather than claiming background recording;
- stage timing marks and duration calculations; any `performance.memory` reading is explicitly labeled JavaScript heap only, not total iOS WebKit process memory.

Contract coverage is run in CI through `tests/navigation-lifecycle-contracts.test.js`. These are deterministic unit tests only. They do not prove iOS event delivery, background GPS continuity, persistent storage or real map-controller behavior. The feature remains disabled in the production PWA pending source integration and actual iPhone testing.


## 9. Existing app camera/GPS characterization (2026-12-07)

Inspection of the packaged V1.6.1 app source found that North-up and GPS-course-up already exist:

- North-up is the default when `followHeading` is false. The `進行方向` control toggles GPS-course-up.
- Course-up uses Geolocation `coords.heading` only when finite and in [0,360), with GPS speed at least 1.5 m/s.
- `NaviCamera.isReliableHeading()` receives only heading and speed. It has no independent compass accuracy or heading-age input; the GPS filter rejects stale position fixes and poor horizontal accuracy, but does not produce a separate heading-confidence score.
- The current source does not subscribe to `DeviceOrientationEvent`; no independent compass-heading mode is present.
- GPS updates recenter the map. The heading toggle controls camera rotation, not a separate follow-location switch. Manual map rotation is not currently characterized as an override that pauses automatic rotation.
- 2D/3D pitch is independent of North-up/course-up.
- GPS track recording is not integrated in the PWA. Track/GPX/IndexedDB contracts remain isolated test specifications.

The added camera/GPS regressions load the real `js/camera.js` and `js/gps.js` modules instead of duplicating their algorithms in test code. Physical iPhone Safari validation remains required for stationary course jitter, GPS accuracy, map gestures, permission changes, app suspension and battery use.
