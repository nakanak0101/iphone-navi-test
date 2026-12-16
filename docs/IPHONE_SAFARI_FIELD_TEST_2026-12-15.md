# iPhone Safari field-test checklist — 2026-12-15

Status: preparation checklist only. No physical iPhone test is claimed by CI.

## Preconditions

- Use only a Chiba package artifact whose GitHub Actions run completed successfully.
- Verify the artifact's ZIP integrity, build-info.json provenance, runtime JavaScript SHA-256 values, and schemaVersion 3 compatibility before copying it to the iPhone.
- Keep the CSR/NAVICSR1 artifact separate. The production app must continue to load the schemaVersion 3 JSON.gz routing graph unless an explicit experiment flag is enabled.
- Use a test device with enough free storage. Record model, iOS version, Safari version, free storage, and whether the PWA is installed to Home Screen.
- Do not overwrite an existing working install until the test package is identified and its provenance recorded.

## Test sequence

1. **First launch / shell-only:** Open the PWA online, then verify the shell and MapLibre UI initialize without an automatic large routing-graph load. Record startup time and Safari memory-related termination, if any.
2. **Regional data install:** Start the Chiba offline package download. Record displayed total bytes, downloaded bytes, integrity progress, storage preflight result, and elapsed time. Confirm the installed-region state persists after closing and reopening Safari.
3. **Map rendering:** Turn off network access after install. Confirm local PMTiles tiles render while panning/zooming around Chiba City, Kotehashidai, Makuhari, and central Chiba. Record missing-tile areas and console errors.
4. **Address/POI search:** Test Japanese partial matches, kanji/kana variants, and known POIs. Confirm selecting a result recenters the map and does not depend on network access.
5. **Routing:** Test short local and cross-city routes, then a route crossing major roads. Check route geometry, ETA, one-way direction handling, and turn restrictions. Follow all road signs and local traffic rules; this is a software validation exercise, not a substitute for road signage.
6. **Spatial lookup:** Repeatedly trigger GPS/nearest-road lookup while stationary and while moving slowly in a safe test environment. Record latency and confirm the spatial index is built once and reused. Do not use a numeric CI benchmark as an iPhone performance guarantee.
7. **Safe Mode recovery:** In a test-only profile, simulate an interrupted graph load (terminate Safari during graph loading if safe to do so). On next launch, confirm the app enters Safe Mode, does not automatically repeat the large load, and does not enable routing until a successful explicit retry. Verify that missing regional data produces a clear install-first message.
8. **Failure/retry:** In a test-only profile, use a deliberately invalid package fixture or interrupted download. Confirm failed verification does not mark the region installed, does not clear a graph-boot marker prematurely, and offers a recoverable retry path.
9. **Restart/persistence:** Close the PWA, force-quit Safari, reopen in airplane mode, and verify the installed map and routing data state. Record whether Safari storage eviction occurred.
10. **Cache isolation:** Switch between Chiba and another region only when a second region fixture exists. Confirm cached data and version identifiers do not cross-contaminate regions.

## Results to record

| Field | Value |
|---|---|
| Device / model | |
| iOS version | |
| Safari version | |
| PWA Home Screen install | |
| Free storage before / after | |
| Artifact workflow run / commit | |
| Package ZIP bytes / SHA-256 | |
| Build-info sourceCommit / run ID | |
| Test step | PASS / FAIL / NOT RUN |
| Elapsed time / observations | |
| Console error / screenshot reference | |

## Current limitations to keep visible

- PMTiles installation now prefers an incremental `Response.body` reader, verifies catalog-defined chunks, and writes verified chunks into IndexedDB staging records. The installed-region manifest is published only after the expected bytes and hashes pass, and the PMTiles client reads through a custom range source. The legacy Blob-backed path remains for older installs. CI storage simulations do not prove Safari's actual IndexedDB transaction, quota, eviction, or process-termination behavior; automatic interrupted-transfer HTTP resume is not included.
- CI synthetic and Node tests do not prove iPhone Safari behavior, storage quotas, tab eviction, device memory pressure, or real GPS accuracy.
- Build-time performance and Node.js spatial-index microbenchmarks are not Safari device performance measurements.
- The OSM unsupported-semantics counters currently have source-PBF-wide scope; do not present them as Chiba-only counts.
- CSR/NAVICSR1 remains experimental and separate from the production JSON.gz package.

## Acceptance

The device test is considered passed only when all required steps above are executed on an actual iPhone and the results are recorded. CI success alone must never be described as an iPhone field-test pass.
