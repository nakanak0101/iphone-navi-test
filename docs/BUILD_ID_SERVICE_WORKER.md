# BUILD_ID Service Worker cache isolation (PR-B)

Status: independent test-candidate overlay; no release/deploy.

## Before / After
- Before: fixed v165 cache name; activation removed only the v16 prefix; fetch used global caches.match, so a stale response could be found in another old cache; data/build-info.json was not network-only; registration did not request updateViaCache:none or check for updates.
- After: deterministic 12-hex BUILD_ID generated from sorted shell, required vendor runtime and offline-assets contents. sw.js and js/build-id.js embed the ID; generated identity files are excluded from their own hash inputs. Cache name is iphone-navi-shell-<BUILD_ID>.

## Behavior
- Activation deletes prior Cache Storage app-shell caches with the iphone-navi-shell- namespace only. It does not open/delete IndexedDB.
- Fetch cache-first reads only the current cache. No global caches.match lookup remains.
- data/regions, data/catalog.json and data/build-info.json use fetch with cache:no-store.
- SW answers message type get-build with BUILD_ID and CACHE for diagnostics.
- Registration uses updateViaCache:none and checks at startup and when visible, throttled to 10 minutes.
- New-version/failure banners are Japanese. The app never reloads automatically; explicit reload refuses while route guidance, GPS watching, or graph boot protection is active.

## Tests
- Exact-anchor, idempotency and fail-closed patcher tests.
- BUILD_ID stability, single-byte runtime change sensitivity and self-exclusion tests.
- SW VM tests for current-cache-only lookup, old app-shell deletion, network-only build-info and get-build message.
- Runtime syntax checks.

## Not verified
Physical iPhone Safari update timing, install behavior if any offline asset fails, controllerchange UI, offline retry and actual preservation of real-device IndexedDB data. Tests assert that the SW overlay does not touch IndexedDB; device state remains unverified.

SchemaVersion 3, routing data, existing IndexedDB stores/keys, MapLibre/PMTiles architecture and normal routing behavior are unchanged.
