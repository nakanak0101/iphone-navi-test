# Safe Mode map-only regression and no-undef gate

Status: isolated Draft PR candidate based on the Run #169 package workflow.

## Before / After

- Before: Run #138's Safe Mode map-only path referenced `building3d` although the setting is declared as `buildings3d`. Calling `loadOfflineMapOnly()` could throw ReferenceError before the Safe Mode legend was updated.
- Run #169 already contains the corrected plural identifier. This PR prevents regression by exercising the production function and enabling ESLint `no-undef` for every shipped `js/*.js` file and `sw.js`.
- After: `loadOfflineMapOnly()` is executed in a deterministic browser/MapLibre Proxy harness. The test asserts initialization, boolean building setting, visible MapLibre container, hidden legacy canvas and Japanese Safe Mode legend.

## Tests

- `tests/map-only-safe-mode.test.js`: executes the production `loadOfflineMapOnly()` function in a host-side VM harness.
- ESLint flat config enables only `no-undef` for runtime scripts, with explicit browser and Navi globals.
- `tests/test_no_undef_mutation.py`: deliberately mutates `buildings3d` to `building3d` and requires ESLint to report the undefined identifier.
- `node --check` is run on the candidate runtime JavaScript.

## Not verified

- Native iPhone Safari MapLibre pixel rendering.
- Actual PMTiles painting, GPS marker visibility or iOS lifecycle.
- No production runtime behavior is changed by the lint config or test harness.

SchemaVersion 3 JSON.gz, IndexedDB data, Safe Mode, MapLibre/PMTiles and normal routing behavior are unchanged. The workflow only downloads the fixed Run #169 package and validates it; it does not deploy.
