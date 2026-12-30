# Map-first iPhone viewport layout

## Goal
Give the map more vertical room on iPhone while preserving the current navigation controls and runtime behavior.

## Changes
- The map viewport gets a minimum height of max(42dvh, 280px) on standard-height viewports.
- The bottom panel is capped at min(36dvh, 300px) and becomes internally scrollable when its contents do not fit.
- Metrics, search and action controls use slightly tighter spacing and sizing but remain visible and retain all IDs.
- The long Safe Mode explanation is placed inside a collapsed native details disclosure. The existing status paragraph ID remains in place for app.js text updates. The existing retry/settings action button stays outside the disclosure and remains visible when shown by the app.
- Short landscape viewports use a separate compact rule so the map remains usable.
- CSS/HTML only: all JS files are byte-for-byte unchanged by the patcher. MapLibre/PMTiles, GPS, routing and IndexedDB are not modified.

## Before / After
- Before: map height is whatever remains after the full-height bottom panel. A long Safe Mode message increases panel height and shrinks the map; the bottom panel has no internal max-height or scroll region.
- After: a bounded, scrollable bottom panel gives the map a larger predictable share of the viewport; verbose Safe Mode detail is collapsed by default.

## Tests
- tests/test_map_first_layout.py: map sizing/scroll rules, collapsible Safe Mode message, preserved navigation element IDs, malformed partial patch rejection, idempotency, and JS byte-for-byte immutability.
- CI checks CSS/HTML patches applied twice, full package IDs, JS hashes unchanged, BUILD_ID/build-info regeneration and final extracted-ZIP verification.

## Not verified
Actual iPhone visual comparison is pending. The height values are conservative initial targets; iPhone SE-size, standard, Pro Max, landscape and Safari address-bar changes require device screenshots. No claim of physical-device visual validation is made.

No SchemaVersion 3 JSON.gz, IndexedDB, routing, GPS, MapLibre/PMTiles or app JavaScript changes. Draft only, no deployment.
