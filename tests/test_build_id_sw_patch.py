#!/usr/bin/env python3
import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]

def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

patch = load(ROOT / "tools/apply_build_id_sw_patch.py", "build_id_sw_patch")
builder = load(ROOT / "tools/generate_runtime_build_id.py", "runtime_build_id")

SW_BASE = """const CACHE = "iphone-navi-shell-v164-offline";
const SHELL = [
  "./js/stage-diagnostics.js",
  "./", "./index.html", "./manifest.webmanifest", "./css/navi.css",
  "./js/graph.js", "./js/app.js",
  "./assets/protomaps/offline-assets.json"
];
const REQUIRED_RUNTIME = ["./vendor/maplibre-gl.js", "./vendor/pmtiles.js"];
""" + patch.OLD_ACTIVATE + "\n\n" + patch.OLD_NETWORK_ONLY + "\n\n" + patch.OLD_FETCH

INDEX_BASE = """<body>
<script src="js/graph.js"></script>
<dialog>
</dialog>
</div>
</body></html>
"""
APP_BASE = """  if("serviceWorker" in navigator && location.protocol!=="file:"){
    navigator.serviceWorker.register("./sw.js").then(()=>$("systemStatus").textContent="オフラインキャッシュ対応")
      .catch(()=>$("systemStatus").textContent="キャッシュ登録失敗");
  } else $("systemStatus").textContent="HTTPS環境で利用してください";
"""

def make_package(root: Path):
    for name in [
        "index.html", "manifest.webmanifest", "css/navi.css",
        "js/stage-diagnostics.js", "js/graph.js", "js/app.js",
        "vendor/maplibre-gl.js", "vendor/pmtiles.js",
        "assets/protomaps/tile.pbf"
    ]:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(name.encode("utf-8"))
    (root / "assets/protomaps/offline-assets.json").write_text(
        '["./assets/protomaps/tile.pbf"]', encoding="utf-8"
    )
    (root / "sw.js").write_text(patch.patch_sw(SW_BASE), encoding="utf-8")
    (root / "index.html").write_text(patch.patch_index(INDEX_BASE), encoding="utf-8")
    (root / "js/app.js").write_text(patch.patch_app(APP_BASE), encoding="utf-8")
    (root / "css/navi.css").write_text(patch.patch_css("body{}"), encoding="utf-8")
    (root / "js/build-id.js").write_text('window.NAVI_BUILD_ID = "dev";\n', encoding="utf-8")

class BuildIdPatchTests(unittest.TestCase):
    def test_sw_index_app_and_css_patch_are_idempotent(self):
        sw = patch.patch_sw(SW_BASE)
        self.assertIn('const BUILD_ID = "__BUILD_ID__";', sw)
        self.assertIn('iphone-navi-shell-" + (BUILD_ID', sw)
        self.assertIn('key.startsWith("iphone-navi-shell-") && key !== CACHE', sw)
        self.assertIn("cache.match(req)", sw)
        self.assertNotIn("caches.match(req)", sw)
        self.assertIn("/data/build-info.json", sw)
        self.assertIn('event.data.type !== "get-build"', sw)
        self.assertEqual(patch.patch_sw(sw), sw)

        index = patch.patch_index(INDEX_BASE)
        self.assertIn('<script src="js/build-id.js"></script>', index)
        self.assertIn('id="swUpdateBanner"', index)
        self.assertEqual(patch.patch_index(index), index)

        app = patch.patch_app(APP_BASE)
        self.assertIn('register("./sw.js",{updateViaCache:"none"})', app)
        self.assertIn("naviSwUpdateInterval=10*60*1000", app)
        self.assertIn("!activeRoute&&!watching&&!bootProtected", app)
        self.assertEqual(patch.patch_app(app), app)

        css = patch.patch_css("body{}")
        self.assertIn(".sw-update-banner{", css)
        self.assertEqual(patch.patch_css(css), css)

    def test_unknown_source_fails_closed(self):
        with self.assertRaises(ValueError):
            patch.patch_sw('const CACHE = "unrecognized";')
        with self.assertRaises(ValueError):
            patch.patch_app("register service worker differently")

    def test_build_id_is_stable_and_sensitive_to_shell_bytes(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            make_package(root)
            first = builder.build_id(root)
            self.assertEqual(first, builder.build_id(root))
            (root / "js/app.js").write_bytes(b"changed")
            second = builder.build_id(root)
            self.assertNotEqual(first, second)

    def test_generated_sw_and_build_id_module_are_excluded_from_their_own_hash(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            make_package(root)
            first = builder.build_id(root)
            build_id = builder.generate(root)
            self.assertEqual(first, build_id)
            self.assertEqual(build_id, builder.build_id(root))
            generated_sw = (root / "sw.js").read_text(encoding="utf-8")
            self.assertIn(f'const BUILD_ID = "{build_id}";', generated_sw)
            (root / "js/build-id.js").write_text('window.NAVI_BUILD_ID="different";\n')
            self.assertEqual(build_id, builder.build_id(root))

    def test_missing_manifest_assets_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            make_package(root)
            (root / "assets/protomaps/offline-assets.json").write_text(
                '["./assets/protomaps/missing.pbf"]', encoding="utf-8"
            )
            with self.assertRaises(FileNotFoundError):
                builder.build_id(root)

if __name__ == "__main__":
    unittest.main(verbosity=2)
