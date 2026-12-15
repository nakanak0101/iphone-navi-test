"""Static contract checks for the generated offline MapLibre/PMTiles app.

These source checks validate wiring and packaged local dependencies. They do not
claim browser rendering, iOS Safari behavior, or device performance.
"""

from __future__ import annotations

import argparse
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT
INTEGRATION_DIR = ROOT


def read_text(path: str) -> str:
    return (APP_DIR / path).read_text(encoding="utf-8")


class OfflineMapRuntimeContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.adapter = (APP_DIR / "js/maplibre-adapter.js").read_text(encoding="utf-8")
        cls.app = (APP_DIR / "js/app.js").read_text(encoding="utf-8")
        cls.sw = (APP_DIR / "sw.js").read_text(encoding="utf-8")
        cls.css = (APP_DIR / "css/navi.css").read_text(encoding="utf-8")
        cls.html = (APP_DIR / "index.html").read_text(encoding="utf-8")

    def test_pmtiles_file_source_is_registered_with_maplibre(self) -> None:
        self.assertIn("new pmtiles.FileSource(file)", self.adapter)
        self.assertIn('maplibregl.addProtocol("pmtiles", protocol.tile)', self.adapter)
        self.assertIn("protocol.add(archive)", self.adapter)
        self.assertIn('url: "pmtiles://" + file.name', self.adapter)

    def test_map_initialization_waits_for_map_load(self) -> None:
        self.assertIn('container: "mapLibre"', self.adapter)
        self.assertIn('map.once("load", resolve)', self.adapter)
        self.assertIn("ready = true", self.adapter)

    def test_saved_chiba_region_restores_through_maplibre_path(self) -> None:
        self.assertIn('await loadOfflineRegion("chiba")', self.app)
        self.assertIn("NaviMapLibre.init(region,tileBlob)", self.app)
        self.assertIn("NaviMapLibre.setRoute", self.app)
        self.assertIn("NaviMapLibre.setGps", self.app)

    def test_map_container_is_sized_and_hidden_state_is_explicit(self) -> None:
        self.assertIn('<div id="mapLibre" hidden></div>', self.html)
        self.assertRegex(self.css, r"#mapLibre\s*\{[^}]*position:absolute[^}]*inset:0")
        self.assertIn("#mapLibre[hidden]{display:none}", self.css)

    def test_service_worker_caches_required_map_runtime(self) -> None:
        for path in (
            "./vendor/maplibre-gl.js",
            "./vendor/maplibre-gl.css",
            "./vendor/pmtiles.js",
            "./vendor/basemaps.js",
        ):
            self.assertIn(path, self.sw)
        self.assertIn('url.pathname.includes("/data/regions/")', self.sw)
        self.assertIn('fetch(req, { cache: "no-store" })', self.sw)

    def test_local_map_assets_manifest_is_valid_json(self) -> None:
        assets = json.loads((APP_DIR / "assets/protomaps/offline-assets.json").read_text(encoding="utf-8"))
        self.assertIsInstance(assets, list)
        self.assertGreater(len(assets), 0)
        self.assertEqual(len(assets), len(set(assets)))
        self.assertTrue(any("fonts/" in item for item in assets))
        self.assertTrue(any("sprites/" in item for item in assets))

    def test_csr_experiment_is_not_wired_into_production_startup(self) -> None:
        self.assertNotIn("NaviCSR", self.app)
        self.assertNotIn("loadBinary", self.app)

    def test_chiba_region_payload_is_present(self) -> None:
        self.assertTrue((APP_DIR / "data/regions/chiba/chiba.pmtiles").is_file())
        self.assertTrue((APP_DIR / "data/regions/chiba/chiba-routing.json.gz").is_file())
        self.assertTrue((INTEGRATION_DIR / "iphone_navi_v1_6.zip").is_file())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", type=Path, default=ROOT)
    parser.add_argument("--integration-dir", type=Path, default=ROOT)
    args, unittest_args = parser.parse_known_args()
    if not args.app_dir.is_dir():
        parser.error(f"app directory does not exist: {args.app_dir}")
    if not args.integration_dir.is_dir():
        parser.error(f"integration source directory does not exist: {args.integration_dir}")
    APP_DIR = args.app_dir.resolve()
    INTEGRATION_DIR = args.integration_dir.resolve()
    unittest.main(argv=[__file__, *unittest_args], verbosity=2)
