#!/usr/bin/env python3
import importlib.util
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]

def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

regen = load(ROOT / "tools/regenerate_candidate_build_info.py", "regen_build_info")
verify = load(ROOT / "tools/verify_final_package.py", "verify_final_package")

def write(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    path.chmod(0o644)

def make_package(root: Path):
    files = {
        "index.html": b"<html></html>",
        "manifest.webmanifest": b'{"name":"NAVI"}',
        "css/navi.css": b"body{}",
        "js/app.js": b"window.app=true;",
        "js/build-id.js": b'window.NAVI_BUILD_ID = "abcdef123456";',
        "vendor/maplibre-gl.js": b"window.maplibregl={};",
        "sw.js": (
            'const BUILD_ID = "abcdef123456";\n'
            'const CACHE = "iphone-navi-shell-" + (BUILD_ID === "__BUILD_ID__" ? "dev" : BUILD_ID);\n'
        ).encode()
    }
    for rel, data in files.items():
        write(root / rel, data)

    pmtiles = b"0123456789abcdef"
    write(root / "data/regions/chiba/chiba.pmtiles", pmtiles)
    chunks = [hashlib.sha256(pmtiles[i:i+4]).hexdigest() for i in range(0, len(pmtiles), 4)]
    catalog = {
        "schemaVersion": 1,
        "regions": {
            "chiba": {
                "region": "chiba",
                "status": "ready",
                "files": [{
                    "key": "chiba",
                    "name": "chiba.pmtiles",
                    "url": "./data/regions/chiba/chiba.pmtiles",
                    "bytes": len(pmtiles),
                    "sha256": hashlib.sha256(pmtiles).hexdigest(),
                    "sha256ChunkBytes": 4,
                    "sha256Chunks": chunks
                }]
            }
        }
    }
    write(root / "data/catalog.json", json.dumps(catalog).encode())
    write(root / "data/build-info.json", json.dumps({
        "schemaVersion": 1,
        "sourceCommit": "src123",
        "workflowRunId": "50750915307",
        "runAttempt": "1",
        "createdAtUtc": "before"
    }).encode())
    return catalog

def generate(root):
    regen.regenerate(
        root,
        github_sha="head123",
        pr_head_sha="prhead123",
        base_sha="base123",
        event="pull_request",
        run_id="600",
        run_attempt="2"
    )

class BuildInfoFinalPackageTests(unittest.TestCase):
    def make_verified(self, root):
        make_package(root)
        generate(root)
        result = verify.verify(root)
        self.assertEqual(result["buildId"], "abcdef123456")
        return result

    def test_regenerates_runtime_inventory_and_verifies_all_metadata(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            result = self.make_verified(root)
            info = json.loads((root / "data/build-info.json").read_text())
            self.assertIn("js/app.js", info["runtimeJs"])
            self.assertIn("js/build-id.js", info["runtimeJs"])
            self.assertIn("vendor/maplibre-gl.js", info["runtimeJs"])
            for rel in ["sw.js", "index.html", "css/navi.css", "manifest.webmanifest"]:
                self.assertIn(rel, info["runtimeJs"])
            self.assertEqual(info["githubSha"], "head123")
            self.assertEqual(info["prHeadSha"], "prhead123")
            self.assertEqual(info["baseSha"], "base123")
            self.assertEqual(info["event"], "pull_request")
            self.assertEqual(info["runId"], "600")
            self.assertEqual(info["runAttempt"], "2")
            self.assertEqual(result["pmtilesChunks"], 4)

    def test_one_byte_js_drift_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.make_verified(root)
            with (root / "js/app.js").open("ab") as stream:
                stream.write(b"x")
            with self.assertRaisesRegex(ValueError, "runtime byte count mismatch|runtime SHA-256 mismatch"):
                verify.verify(root)

    def test_unlisted_runtime_js_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.make_verified(root)
            write(root / "js/unlisted.js", b"window.extra=true;")
            with self.assertRaisesRegex(ValueError, "runtimeJs inventory mismatch"):
                verify.verify(root)

    def test_non_others_readable_file_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.make_verified(root)
            (root / "js/app.js").chmod(0o600)
            with self.assertRaisesRegex(ValueError, "not others-readable"):
                verify.verify(root)

    def test_build_id_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.make_verified(root)
            (root / "js/build-id.js").write_text('window.NAVI_BUILD_ID = "000000000000";')
            with self.assertRaisesRegex(ValueError, "BUILD_ID mismatch"):
                verify.verify(root)

    def test_catalog_byte_hash_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.make_verified(root)
            with (root / "data/catalog.json").open("ab") as stream:
                stream.write(b" ")
            with self.assertRaisesRegex(ValueError, "catalog byte count mismatch|catalog SHA-256 mismatch"):
                verify.verify(root)

    def test_pmtiles_chunk_manifest_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.make_verified(root)
            catalog_path = root / "data/catalog.json"
            catalog = json.loads(catalog_path.read_text())
            catalog["regions"]["chiba"]["files"][0]["sha256Chunks"][0] = "0" * 64
            catalog_data = json.dumps(catalog).encode()
            write(catalog_path, catalog_data)
            info_path = root / "data/build-info.json"
            info = json.loads(info_path.read_text())
            info["catalog"]["bytes"] = len(catalog_data)
            info["catalog"]["sha256"] = hashlib.sha256(catalog_data).hexdigest()
            write(info_path, json.dumps(info).encode())
            with self.assertRaisesRegex(ValueError, "PMTiles chunk SHA-256 mismatch"):
                verify.verify(root)

    def test_sw_build_id_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.make_verified(root)
            sw_path = root / "sw.js"
            sw_path.write_text(sw_path.read_text().replace("abcdef123456", "000000000000"))
            with self.assertRaisesRegex(ValueError, "BUILD_ID mismatch"):
                verify.verify(root)

if __name__ == "__main__":
    unittest.main(verbosity=2)
