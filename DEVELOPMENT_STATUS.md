# iPhone NAVI — current development status

Last updated: 2026-12-02

## Baseline
- Repository: nakanak0101/iphone-navi-test
- Default branch: main
- Source archive: iphone_navi_v1_6.zip
- Expected app version in the archive: 1.6.1
- Offline-first Chiba regional navigation prototype.

## Existing capabilities in the V1.6.1 source
- Browser-side MapLibre map rendering with locally vendored runtime assets.
- PMTiles map package support.
- IndexedDB storage and startup restoration for downloaded region packages.
- Routing graph, POI and address index generation scripts.
- Service Worker app-shell and local glyph/sprite caching.
- JavaScript test suite, Python routing rules tests, static syntax checks.

## Current CI/deployment
- Workflow: .github/workflows/deploy-chiba.yml
- Trigger: push to main when source ZIP or workflow changes; manual workflow_dispatch.
- Workflow run: https://github.com/nakanak0101/iphone-navi-test/actions/runs/46867223351
- Current state observed: JavaScript test suite and Python/syntax checks completed successfully; Chiba PMTiles/routing/POI/address generation started and was still in progress at last check.
- No successful map build, Pages deployment, or iPhone airplane-mode test has been confirmed yet.

## Main acceptance gates
1. All JS and Python tests pass in GitHub Actions.
2. Chiba PMTiles, routing graph, POI and address indexes build successfully.
3. Offline font/sprite manifest and release validator pass.
4. Static site packages under GitHub Pages size limit and deployment completes.
5. Open deployed site in iPhone Safari, download package online, wait for completion, then verify airplane-mode reload, map display, address/POI search, route calculation, and foreground voice/GPS.
6. Verify iOS persistence/eviction and document limitations. Do not describe background GPS or long-running voice as guaranteed.

## Development discipline
- Keep source-of-truth code in the repository; avoid editing the ZIP blindly unless contents are inspected.
- Use feature branches for substantial changes; keep commits small and verifiable.
- Run the relevant test suite after each code change.
- Do not claim a function works solely because a contract/mock test passes.
