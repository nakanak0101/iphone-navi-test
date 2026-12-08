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


## 9. IndexedDB and orientation prototypes (2026-12-07)

Two independent prototypes are added under `experiments/`:
- `navigation-storage.js`: IndexedDB schema v1 with `tracks`, `trackPoints`, and `settings` stores. Point rows use compound key [trackId, segmentId, sequence]. Batch append updates points and metadata in a single readwrite transaction; invalid data and transaction failure must not advance the point count. The module has no network/upload path and is not loaded by the PWA.
- `navigation-orientation.js`: independent north-up / heading-up / course-up state. Recenter is separate from orientation selection; manual rotation suppresses automatic camera rotation until explicit resume. It rejects stale/inaccurate samples and does not use course while stationary.

A dependency-free fake IndexedDB contract harness exercises the repository's API transaction boundaries in CI. This does not establish iOS Safari quota, eviction or crash durability. Production activation remains blocked on migration review and real iPhone Safari checks.


## 10. iOS Safari compass reference (2026-12-08)

Apple's `webkitCompassHeading` is measured clockwise from magnetic north, not geographic true north. The Safari adapter prototype `safariCompassEventToTrueHeading()` therefore requires a signed local magnetic declination and returns a true-north sample. Declination is east-positive and west-negative, so:

`trueBearing = normalize(magneticBearing + declination)`

The adapter rejects missing declination, negative/invalid compass headings, uncalibrated (`webkitCompassAccuracy < 0`) or over-threshold accuracy, and does not fall back to `alpha`; Apple's documentation states that alpha/beta/gamma are offsets from an arbitrary reference and do not reveal real-world direction.

The declination must be calculated for the current GPS location and date from an offline-capable model such as NOAA WMM2025 (valid through 2029-12-31), not hard-coded for Chiba or any single region. The Chiba example `7.8° magnetic + (−7.8° west declination) = 0° true` is a synthetic sign-convention test, not a production calibration value.

On supporting iOS Safari versions, absolute orientation permission is requested with `DeviceOrientationEvent.requestPermission(true)` from a direct user gesture (for example, a compass-enable button) on a secure HTTPS origin. Feature-detect the method and handle denial/unavailability. No listener, permission prompt or map-camera integration is enabled in the PWA by this experiment.

Actual device magnetometer behavior, local magnetic interference, WMM implementation accuracy, location/date updates, and iPhone Safari permission flows remain unverified on hardware. Until those gates pass, heading-up stays experimental; North-up does not depend on compass access.
