from __future__ import annotations
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apply_stage_diagnostics_precache_patch import patch_text

BASELINE = '''const CACHE = "iphone-navi-shell-v163-offline";
const SHELL = [
  "./", "./index.html", "./manifest.webmanifest", "./css/navi.css",
  "./js/graph.js", "./js/camera.js", "./js/osm-graph.js", "./js/maplibre-adapter.js",
  "./js/router.js", "./js/navigation.js", "./js/storage.js", "./js/data-manager.js",
  "./js/gps.js", "./js/voice.js", "./js/map.js", "./js/app.js",
  "./assets/protomaps/offline-assets.json"
];
const REQUIRED_RUNTIME = [
  "./vendor/maplibre-gl.js", "./vendor/maplibre-gl.css", "./vendor/pmtiles.js", "./vendor/basemaps.js"
];
'''


class StageDiagnosticsPrecacheTests(unittest.TestCase):
    def test_adds_diagnostics_to_shell_and_bumps_cache(self):
        patched = patch_text(BASELINE)
        shell = patched.split("const SHELL = [", 1)[1].split("];", 1)[0]
        self.assertIn('"./js/stage-diagnostics.js"', shell)
        self.assertIn('const CACHE = "iphone-navi-shell-v164-offline";', patched)
        self.assertNotIn('const CACHE = "iphone-navi-shell-v163-offline";', patched)

    def test_is_idempotent(self):
        once = patch_text(BASELINE)
        self.assertEqual(patch_text(once), once)

    def test_unknown_cache_or_shell_layout_fails_closed(self):
        with self.assertRaises(ValueError):
            patch_text(BASELINE.replace("v163", "v165"))
        with self.assertRaises(ValueError):
            patch_text(BASELINE.replace('"./js/navigation.js",', '"./js/no-navigation.js",'))
        with self.assertRaises(ValueError):
            patch_text(BASELINE.replace('"./js/app.js",', '"./js/no-app.js",'))


if __name__ == "__main__":
    unittest.main()
