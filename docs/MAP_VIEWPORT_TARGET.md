# iPhone portrait map viewport target

## Goal
Match the user's December 31 iPhone screenshot annotation: move the visible map bottom down to approximately the white marker line, without removing or changing navigation actions.

## Evidence and sizing rationale
- The reference screenshot is an iPhone portrait viewport approximately 390 × 844 CSS pixels.
- In the supplied screenshot, the current map ends around the top of the metrics panel. The hand-drawn target is roughly 100 CSS pixels lower, near the destination-row area.
- The existing map-first layout caps the bottom panel at 36dvh (up to 300px). The portrait-only refinement caps it at 22dvh (up to 185px), allowing the map's flex area to grow.
- The portrait profile uses a 58dvh / 400px map minimum as a guard, while the bottom panel remains internally scrollable. Compact landscape rules are intentionally left unchanged.

## Scope
- CSS only: `css/navi.css`.
- Retains the existing HTML, element IDs, destination input, route/demo/stop/voice controls, metrics, GPS, MapLibre/PMTiles, routing, and IndexedDB behavior.
- No change to SchemaVersion 3 JSON.gz or saved Safari data.
- The patch is scoped to widths below 700px and heights above 520px; tablet and short-landscape layouts retain their existing rules.

## Validation
- Patcher idempotency and fail-closed behavior.
- Full-package test verifies all files other than `css/navi.css` remain byte-for-byte unchanged.
- Existing map-first, diagnostics-wrap, GPS, MapLibre, navigation and storage regression tests still run in the cumulative N4 workflow.
- Physical iPhone screenshot comparison remains required. CI cannot certify that the white-line alignment is exact.
