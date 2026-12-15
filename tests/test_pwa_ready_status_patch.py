#!/usr/bin/env python3
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from apply_pwa_ready_status_patch import OLD, patch_app


class ServiceWorkerReadinessPatchTests(unittest.TestCase):
    def test_waits_for_active_worker_and_disables_http_cache_for_updates(self):
        patched = patch_app(OLD)
        self.assertIn('register("./sw.js",{updateViaCache:"none"})', patched)
        self.assertIn("await navigator.serviceWorker.ready", patched)
        self.assertIn("registration.active||navigator.serviceWorker.controller", patched)
        self.assertIn('textContent="オフラインキャッシュ有効"', patched)
        self.assertEqual(patch_app(patched), patched)

    def test_unknown_source_fails_closed(self):
        with self.assertRaises(ValueError):
            patch_app('if("serviceWorker" in navigator){ navigator.serviceWorker.register("./other.js"); }')


if __name__ == "__main__":
    unittest.main()
