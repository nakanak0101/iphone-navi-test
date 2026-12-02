# V1.6.1 improvement backlog and verification status

The original ZIP remains the baseline source archive. The improvements below are **not yet implemented in the ZIP** unless a matching source change and passing CI test are recorded.

## Proposed JavaScript search improvements
- Normalize Japanese full-width forms, address separators and whitespace.
- Search across joined address components, aliases and brand names.
- Rank exact and prefix matches above generic substring matches.
- Bound results and ignore malformed index rows.

Acceptance test: `tests/address-search-regression.test.js`.

**Status:** regression expectations exist in the repository, but the current workflow does not yet copy/run this repository-level test against the extracted ZIP. Do not describe these improvements as shipped until the test is integrated and passes.

## Proposed builder memory/performance improvements
- Compile region-relevant road ways as OSM callbacks arrive rather than retaining all candidate way coordinate arrays.
- Use prepared Shapely geometry for containment checks.
- Preserve structured address components and POI aliases/brands without retaining the entire OSM tag dictionary.
- Stream JSON directly into gzip to avoid an extra full-size UTF-8 allocation.
- Add build report counters for ways, road candidates, compiled roads, POIs and addresses.

**Status:** implementation has not been verified in the source ZIP. The file `tests/build_region_collector_test.py` is currently empty and provides no regression coverage.

## Required next steps
1. Inspect the extracted V1.6.1 source files before editing; do not patch ZIP internals by guesswork.
2. Implement search changes in `js/osm-graph.js` and add tests for Japanese address normalization, aliases, ranking, malformed records and result limits.
3. Implement streaming/geometry optimizations in `tools/build_region.py`; add meaningful collector tests and compare output counts against a baseline fixture.
4. Wire repository-level tests into GitHub Actions after extraction.
5. Run the full real Kanto PBF build and compare memory, duration, output counts, PMTiles verification and package size.
6. Only then update this document to mark each improvement implemented.

Synthetic tests do not replace a real Kanto PBF build or an iPhone Safari field test.
