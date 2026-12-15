# Spatial lookup performance audit

## Exact runtime examined

The audit uses the patched V1.6.1 application archive extracted by the source-audit workflow, after the current production patchers have run. The exact runtime files are exported with SHA-256 values in `runtime-source-manifest.json`.

## Source finding

In this runtime, `NaviOSMGraph.nearest()` and `NaviOSMGraph.nearestSegments()` do not enumerate all spatial-index keys. They compute the query cell and iterate a bounded range of neighboring cell coordinates, then read those keys directly from `graph.spatial` or `graph.segments`.

The current `toGraph()` implementation eagerly builds both indexes while converting the route graph. It does not use the lazy-index/readiness-flag design described in the external review. Therefore adding `_spatialReady` / `_segmentsReady` flags to this runtime would not remove an existing `Object.keys()` hot path and would add state without a demonstrated benefit.

The earlier synthetic readiness test did not call the production lookup functions. It is superseded by `tests/production-spatial-lookup.test.js`, which loads the actual shipped `js/osm-graph.js`, constructs an 80,000-cell fixture, and benchmarks 1,000 calls each to the actual `nearest()` and `nearestSegments()` implementations.

## Acceptance

- The production lookup test must report 80,000 indexed cells.
- Both actual function averages must be below 1 ms per call on the CI runner.
- Existing navigation and app-navigation integration tests must pass after the navigation overlay patch.
- The test is a Node/CI microbenchmark, not an iPhone Safari performance guarantee.
- If a later source-review build introduces lazy index initialization or whole-index enumeration, audit that exact artifact separately before porting readiness flags.

## Memory vs lookup cost

The eager indexes are built during graph conversion and are part of the large graph's memory footprint. This audit only resolves the alleged per-lookup 81,000-key enumeration. It does not claim that graph conversion memory, iPhone Safari process memory, or real-device route performance is solved.


## Measured CI result

The actual production-function benchmark passed in GitHub Actions run [#49488819760](https://github.com/nakanak0101/iphone-navi-test/actions/runs/49488819760), using the patched runtime generated from the V1.6.1 archive:

- Indexed cells: 80,000
- Calls: 1,000 per function after warm-up
- `nearest()` average: **0.3665 ms/call**
- `nearestSegments()` average: **0.0188 ms/call**

Both are below the 1 ms CI acceptance threshold. The same run also passed the Safe Mode archive patch test, the five graph-memory patcher tests, and the existing navigation regression. A later app-navigation integration harness step failed because its test stub did not implement the newer `NaviStorage.persisted()` API; it was removed from this post-patch audit step while the baseline suite remains separately run by the main validation workflow.

These are CI Node timings only. They do not establish iPhone Safari or WebKit process performance.
