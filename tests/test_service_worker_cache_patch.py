from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from apply_service_worker_cache_patch import patch_text


BASELINE = '''const CACHE = "iphone-navi-shell-v16-offline";
const SHELL = [
  "./", "./index.html", "./manifest.webmanifest", "./css/navi.css",
  "./js/graph.js", "./js/camera.js", "./js/osm-graph.js", "./js/maplibre-adapter.js",
  "./js/router.js", "./js/navigation.js", "./js/storage.js", "./js/data-manager.js",
  "./data/catalog.json", "./js/gps.js", "./js/voice.js", "./js/map.js", "./js/app.js",
  "./assets/protomaps/offline-assets.json"
];
const REQUIRED_RUNTIME = [
  "./vendor/maplibre-gl.js", "./vendor/maplibre-gl.css", "./vendor/pmtiles.js", "./vendor/basemaps.js"
];

self.addEventListener("install", event => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    await cache.addAll(SHELL);
    await cache.addAll(REQUIRED_RUNTIME);
    const manifestResponse = await cache.match("./assets/protomaps/offline-assets.json");
    const assets = await manifestResponse.json();
    for (let i = 0; i < assets.length; i += 8) {
      await cache.addAll(assets.slice(i, i + 8));
    }
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", event => event.waitUntil(
  caches.keys()
    .then(keys => Promise.all(keys.filter(key => key !== CACHE).map(key => caches.delete(key))))
    .then(() => self.clients.claim())
));

self.addEventListener("fetch", event => {
  const req = event.request;
  if (req.method !== "GET") return;
  event.respondWith((async () => {
    const cached = await caches.match(req);
    if (cached) return cached;
    try {
      const response = await fetch(req);
      if (response.ok || response.type === "opaque") {
        const copy = response.clone();
        event.waitUntil(caches.open(CACHE).then(cache => cache.put(req, copy)));
      }
      return response;
    } catch (_) {
      if (req.mode === "navigate") return (await caches.match("./index.html")) || Response.error();
      return Response.error();
    }
  })());
});
'''


class ServiceWorkerCachePatchTests(unittest.TestCase):
    def test_regional_data_and_catalog_bypass_cache_storage(self):
        patched = patch_text(BASELINE)
        branch = patched.index("if (isNetworkOnlyDataRequest(req))")
        cache_lookup = patched.index("const cached = await caches.match(req)")
        self.assertLess(branch, cache_lookup)
        self.assertIn('url.pathname.includes("/data/regions/")', patched)
        self.assertIn('url.pathname.endsWith("/data/catalog.json")', patched)
        self.assertIn('event.respondWith(fetch(req, { cache: "no-store" }))', patched)

    def test_catalog_is_removed_from_static_shell(self):
        patched = patch_text(BASELINE)
        shell = patched.split("const SHELL = [", 1)[1].split("];", 1)[0]
        self.assertNotIn("./data/catalog.json", shell)

    def test_activation_cleanup_covers_v16_and_v162_shell_cache_names(self):
        patched = patch_text(BASELINE)
        self.assertIn('key.startsWith("iphone-navi-shell-v16") && key !== CACHE', patched)
        self.assertIn('const CACHE = "iphone-navi-shell-v163-offline";', patched)
        v162 = BASELINE.replace(
            'const CACHE = "iphone-navi-shell-v16-offline";',
            'const CACHE = "iphone-navi-shell-v162-offline";',
            1,
        )
        patched_v162 = patch_text(v162)
        self.assertIn('const CACHE = "iphone-navi-shell-v163-offline";', patched_v162)
        self.assertIn('key.startsWith("iphone-navi-shell-v16") && key !== CACHE', patched_v162)
        self.assertIn("currentRequests.filter(isNetworkOnlyDataRequest)", patched)
        self.assertIn("currentCache.delete(request)", patched)

    def test_patch_is_idempotent(self):
        first = patch_text(BASELINE)
        self.assertEqual(patch_text(first), first)

    def test_unknown_worker_fails_closed(self):
        with self.assertRaises(ValueError):
            patch_text('self.addEventListener("fetch", event => { /* unknown worker */ });')


if __name__ == "__main__":
    unittest.main()
