# Regional graph load: raw metadata use-after-release

## Finding

In the exact Run #169 offline package (workflow run 50750915307), `js/app.js` runs:

1. `graph=NaviOSMGraph.toGraph(raw)`
2. `raw=null`
3. later reads `raw.metadata` and `raw.turnRestrictions` during the tiles phase.

Optional chaining on `raw.metadata?.` does not protect a null `raw` base reference. The deterministic proxy-stub regression test fails before the patch with:

`Cannot read properties of null (reading 'metadata')`

This is a reproducible JavaScript defect independent of iPhone memory limits. It must be fixed before attributing the Safe Mode report to OOM. The user screenshot's persisted phase label `decompress` is not, on its own, proof that this later dereference caused that prior attempt; native iPhone re-test is still needed after this correction.

## Fix

Preserve only the small metadata object and turn-restriction count before releasing the large raw graph, then use those local values during the later tiles/legend stage. Do not retain the full raw graph.

## Validation

- `tests/test_region_metadata_release_patch.py`: patcher exact-anchor, idempotency and fail-closed tests.
- `tests/region-load-metadata.test.js`: executes the production `app.js` in a Proxy-stub browser environment; proves the regional load completes and the turn-restriction legend is populated.
- CI downloads the exact Run #169 artifact and applies the patch to a working copy only.
- No iPhone, real PBF rebuild, or native WebKit memory result is claimed by this PR.

SchemaVersion 3 JSON.gz, router behavior, graph formats and CSR default remain unchanged. Draft only; no merge or deploy.
