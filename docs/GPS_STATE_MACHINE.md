# GPS watch state machine and recovery (PR-D2)

Status: Draft test candidate. No deployment.

## Before / After
- Before: `watching` was the only visible watch state. A geolocation permission error could arrive asynchronously after `NaviGPS.start()` had returned true. Code 1 could stop the native watch while UI continued to show “GPS測位中”; timeout/unavailable errors did not have a separate retry state; permission recovery and stale-watch recovery were not modeled.
- After: explicit states are `idle`, `requesting`, `active`, `waiting-signal`, `denied`, `error`. `userWantsGps` is separate from the current watch handle.
- Code 1 calls `NaviGPS.stop()`, clears `watching`, resets transient GPS/filter state, stops the watchdog and updates controls to denied. The UI gives Japanese Safari Location Services guidance. A new ◎ action can request again when the Permissions API is not reporting persistent denial.
- Codes 2/3 keep the watch active and show “GPS信号を待っています”; the next accepted fix becomes active.
- Initial request reports “GPS測位を要求しました（許可待ち）”. The first accepted location changes to “GPS測位中”.
- Permissions API change to granted automatically restarts only when `userWantsGps` remains true. Explicit stop clears user intent, removes the watchdog timer and prevents auto-resume.
- Visible watchdog checks every 5 seconds, restarts after 20 seconds without a callback, and rate-limits restarts to one per 30 seconds. Returning to visible after 30 seconds without activity can also restart. No coordinate or position content is logged.
- `js/gps.js` generation-token logic is unchanged. Normal route mode still calls the same GPS map branch and keeps its existing behavior.

## Tests
- `tests/test_gps_state_machine_patch.py`: patch contracts, state allow-list and idempotency.
- `tests/app-gps-state-machine.test.js`: fake Geolocation callbacks, fake Permissions API change events and fake timers. Covers code 1, ◎ retry, code 3 retention, accepted-fix recovery, granted auto-resume, stop opt-out, 20s/30s watchdog limits, visibility resume and normal-mode setup.
- Existing PR-C diagnostics and PR-D Safe Mode follow/locate tests are re-run.
- Runtime JS syntax, BUILD_ID regeneration, build-info regeneration and final extracted-ZIP verifier run in CI.

## Not verified
Actual iOS Safari permission prompt copy, Settings app navigation, permission changes while backgrounded, native GPS availability, watchdog timing on a physical iPhone and marker visibility remain device-only. VM tests do not claim physical iPhone verification.

SchemaVersion 3 JSON.gz, IndexedDB records/schema, Safe Mode, MapLibre/PMTiles, graph routing and normal route policy are unchanged. No Pages/Firebase deployment.
