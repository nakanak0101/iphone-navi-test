# GPS watch error recovery (PR-D follow-up)

Status: isolated additive fix on top of the Draft PR-D package. No release/deploy.

## Verified baseline issue
The PR-D candidate's geolocation error callback recorded the error and updated the status line, but did not clear the watching flag when error code 1 (permission denied) arrived asynchronously. The settings UI could therefore continue displaying “GPS測位中”, the settings stop button stayed enabled, and tapping ◎ treated the watch as still active.

## After
- Permission denied (GeolocationPositionError code 1): stop the underlying watch, clear watching, clear Safe Mode first-fix pending state, reset the filter/progress monitor, and show “位置情報が許可されていません”.
- Position unavailable (code 2) and timeout (code 3): retain the active watch, display “GPS再取得中”, and avoid falsely presenting the watch as stopped. The next GPS callback returns the status to “GPS測位中”.
- If the Permissions API state changes to denied while the watch is active, invoke the same permission-denied cleanup path.
- A new user tap on ◎ after a denied state is able to start a new watch request.
- Explicit GPS stop clears transient and denied display state.

## Tests
- tests/test_gps_watch_error_recovery.py: strict source-anchor, idempotency and fail-closed tests.
- tests/app-gps-watch-recovery.test.js: VM test of permission-denied teardown, timeout retry state, recovery on next callback, and Permissions API change event.
- Re-runs PR-D Safe Mode first-fix/locate behavior tests and PR-C GPS privacy/MapLibre diagnostics tests.
- Runtime JS syntax, BUILD_ID regeneration, build-info regeneration and final extracted-ZIP integrity verification.

## Not verified
Actual iOS Safari permission prompt behavior, native location-service errors, permission settings changed outside Safari, and physical GPS reacquisition timing remain device-only. VM tests do not claim real-device verification.

SchemaVersion 3 JSON.gz, IndexedDB stores/keys, MapLibre/PMTiles, Safe Mode camera policy and normal-mode route behavior are unchanged.
