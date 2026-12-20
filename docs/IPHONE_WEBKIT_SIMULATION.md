# iPhone-like WebKit simulation (Run #165 reference)

## Purpose

This is a separate, non-production test harness for repeatable iPhone-like checks in GitHub Actions. It does not modify the NAVI runtime or its release pipeline.

The test fetches the complete offline package artifact produced by **Run #165** (`50584649410`, artifact `iphone-navi-chiba-offline-package`) and serves that exact package locally to Playwright WebKit. The reference artifact is used as a test subject; the CI job does not build, publish, deploy, merge, or replace it.

## What is exercised

- Actual Run #165 package inventory and catalog sizes.
- SHA-256 for the compressed JSON indexes and streamed gzip expansion size for the routing graph.
- Presence of every static file listed by the offline map asset manifest.
- The real app shell in Playwright WebKit with a 390 × 844 CSS-pixel viewport, 3× device scale factor, Playwright tap automation, Japanese locale and timezone. In the successful Run #5, WebKit reported `navigator.maxTouchPoints = 0`; tap automation passing is not equivalent to native iPhone touch hardware.
- Demo route initialization, primary controls, settings dialog, 2D/3D unavailable-state handling and GPS watch path with a synthetic location.
- Service Worker installation/control, cached shell reload with network disabled, and portrait/landscape viewport changes.
- Storage estimate/persistence API availability and `performance.memory` availability when exposed by the engine.
- Browser exceptions and failed requests in the JSON report; an offline screenshot is retained as an Actions artifact.

## Safety / resource boundaries

The 77 MB compressed routing graph is streamed through Node's gzip decoder and counted without retaining the expanded text. The 937 MB expanded JSON is **not** parsed, and the full graph is **not** loaded into WebKit in this first simulation. This deliberately avoids turning a CI smoke test into an uncontrolled multi-gigabyte heap stress test. The PMTiles file is size-checked in the package audit; the app's live region-download and full-map activation flow are not invoked.

## What this cannot prove

Playwright WebKit on a Linux GitHub runner is not iOS Safari. The mobile viewport, touch and geolocation are emulated. This harness cannot reproduce Apple's iOS WebKit process memory ceiling, jetsam termination, real device thermal/power state, native permission prompts, background suspension, or actual GPS radio behavior. `performance.memory` is optional and is not treated as a substitute for iOS process memory. A passing run is a repeatable browser regression signal, not proof that an iPhone XR / iPhone 13 can load the full routing graph.

A physical iPhone test remains mandatory for final memory and offline-navigation acceptance.

## Re-running

The workflow is `.github/workflows/iphone-webkit-simulation.yml`. It runs on changes to this harness and on `workflow_dispatch`. The manual input `source_run_id` defaults to Run #165 and can point at a newer package run while that artifact is still retained. The report and screenshot are uploaded as `iphone-webkit-simulation-report` for download from the Actions run.

No GitHub Pages or Firebase deployment is involved. Keep this PR Draft until separately reviewed.
