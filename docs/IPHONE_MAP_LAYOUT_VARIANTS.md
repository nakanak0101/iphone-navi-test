# iPhone NAVI map-first layout study

Status: design and measurement candidate only; no packaged application source is changed.

## User observation

The Run #169 package was opened on an iPhone in Safari on 2026-12-22. The user reported that the actual map viewport looked too small relative to the header, map controls, metrics and destination panel. The screenshots show portrait Safari and the visible viewport; no exact CSS pixel measurement has yet been collected, so this is a qualitative observation rather than a quantified baseline.

## Three variants to compare

### A. Map-first
- Reduce the header to a compact title / settings row.
- Give the map the largest continuous vertical region.
- Keep essential map actions (recenter, zoom) floating within the map bounds.
- Put destination search and less-used settings in a collapsible sheet.
- Keep Safe Mode / GPS state visible but compact.

### B. Navigation compact
- During active navigation, collapse destination input and secondary controls.
- Retain only essential maneuver instruction plus a slim metrics strip (speed, remaining distance, ETA).
- Let the user expand the full destination / voice / route controls on demand.
- Do not hide GPS / route failure states.

### C. Full controls compacted
- Preserve existing control inventory and general interaction model.
- Reduce redundant padding, height and gaps in header/control groups.
- Reallocate reclaimed vertical space to the map.
- Do not shrink touch targets below a usable size.

## Measurement protocol

Capture each variant at:
- Portrait iPhone viewport (use real device viewport dimensions).
- Landscape iPhone viewport.
- Safari address bar expanded and collapsed.
- Initial shell, active route, and Safe Mode.

Record:
- map container width/height in CSS px;
- map viewport share of visible visualViewport height;
- top/bottom safe-area insets;
- overlap of map controls, maneuver banner and bottom sheet;
- horizontal overflow;
- tap reachability of all actions;
- MapLibre canvas dimensions before/after panel transitions and whether map.resize() is called.

Use screenshots for qualitative review and DOM measurements for repeatability. Do not infer layout from screen pixels alone.

## Candidate selection criteria

Prioritize A for browsing / map exploration and B for active navigation. C remains the conservative fallback. Prefer a stateful layout that changes between browse and navigation modes instead of keeping all controls permanently expanded.

## Invariants

- Map viewport expansion must not alter graph, routing, GPS acquisition, coordinate transforms, route geometry, SchemaVersion 3, storage, or offline package manifests.
- GPS marker visibility and Safe Mode error reporting must remain visible and are tested separately under Issue #61 / PR #63.
- On every panel state / viewport change, resize the MapLibre map canvas correctly without losing center, zoom, bearing or route overlays.
- Safari VisualViewport / safe-area changes must not cause fixed-height clipping or horizontal scroll.
- Touch actions remain usable with one hand; avoid placing essential buttons under the bottom browser chrome.

## Implementation plan

1. Extract the exact app source tree using the repository's archive workflow or a verified artifact; measure current map/header/panel dimensions.
2. Build three isolated CSS/HTML prototypes or screenshot fixtures that do not touch release source.
3. Run portrait/landscape and Safe Mode visual regressions.
4. Select a variant with explicit tradeoffs and attach before/after screenshots.
5. Only then prepare a patcher-based candidate against the pinned app archive; run existing JS tests and MapLibre resize tests.
6. Test on physical iPhone Safari before considering integration.

No merge or Pages/Firebase deployment is part of this study.
