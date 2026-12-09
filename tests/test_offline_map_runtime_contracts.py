"""Static contract checks for the production offline MapLibre/PMTiles runtime.

These checks verify source wiring and packaged local dependencies. They do not
claim browser rendering, device performance, or iOS Safari validation.
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_text(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


class OfflineMapRuntimeContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        # CI applies deterministic patches to this V1.6.1 application tree.
        cls.adapter = read_text("js/maplibre-adapter.js")
        cls.app = read_text("js/app.js")
        cls.sw = read_text("sw.js")
        cls.css = read_text("css/navi.css")
        cls.html = read_text("index.html")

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
        self.assertIn('NaviMapLibre.init(region,tileBlob)', self.app)
        self.assertIn("NaviMapLibre.setRoute", self.app)
        self.assertIn("NaviMapLibre.setGps", self.app)

    def test_map_container_is_sized_and_hidden_state_is_explicit(self) -> None:
        self.assertIn('<div id="mapLibre" hidden></div>', self.html)
        self.assertRegex(self.css, r"#mapLibre\\s*\\{[^}]*position:absolute[^}]*inset:0")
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
        assets = json.loads(read_text("assets/protomaps/offline-assets.json"))
        self.assertIsInstance(assets, list)
        self.assertGreater(len(assets), 0)
        self.assertEqual(len(assets), len(set(assets)))
        self.assertTrue(any("fonts/" in item for item in assets))
        self.assertTrue(any("sprites/" in item for item in assets))

    def test_csr_experiment_is_not_wired_into_production_startup(self) -> None:
        self.assertNotIn("NaviCSR", self.app)
        self.assertNotIn("loadBinary", self.app)


if __name__ == "__main__":
    unittest.main(verbosity=2)
