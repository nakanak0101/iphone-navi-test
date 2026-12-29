import hashlib
import importlib.util
import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERIFY = ROOT / "tools/verify_build_info.py"
GENERATOR_SPEC = importlib.util.spec_from_file_location(
    "generate_runtime_build_id", ROOT / "tools/generate_runtime_build_id.py"
)
GENERATOR = importlib.util.module_from_spec(GENERATOR_SPEC)
GENERATOR_SPEC.loader.exec_module(GENERATOR)

sha = lambda data: hashlib.sha256(data).hexdigest()

def make_package(root: Path, root_relative: bool = True):
    files = {
        "sw.js": b'const BUILD_ID = "abc123abc123";\nconst CACHE = "iphone-navi-shell-" + BUILD_ID;\nconst SHELL=["./","./index.html","./js/app.js","./js/build-id.js","./css/navi.css","./manifest.webmanifest","./assets/protomaps/offline-assets.json"];\nconst REQUIRED_RUNTIME=["./vendor/maplibre-gl.css","./vendor/maplibre-gl.js"];\n',
        "index.html": b"<html></html>\n",
        "manifest.webmanifest": b'{"name":"test"}\n',
        "css/navi.css": b"body{}\n",
        "js/app.js": b"console.log('app');\n",
        "js/build-id.js": b'window.NAVI_BUILD_ID = "abc123abc123";\n',
        "vendor/maplibre-gl.css": b"/* map css */\n",
        "vendor/maplibre-gl.js": b"window.maplibre={};\n",
        "assets/protomaps/offline-assets.json": b'["assets/protomaps/dummy.pmtiles"]\n',
        "assets/protomaps/dummy.pmtiles": b"tiles",
        "data/catalog.json": json.dumps({"regions": {"r": {"files": []}}}).encode(),
    }
    for rel, payload in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        path.chmod(0o644)
    runtime_paths = [
        "sw.js", "index.html", "manifest.webmanifest", "css/navi.css",
        "js/app.js", "js/build-id.js", "vendor/maplibre-gl.css", "vendor/maplibre-gl.js"
    ]
    if root_relative:
        runtime = {rel: {"bytes": len(files[rel]), "sha256": sha(files[rel])} for rel in runtime_paths}
    else:
        legacy_keys = {
            "sw.js": "sw.js",
            "index.html": "index.html",
            "manifest.webmanifest": "manifest.webmanifest",
            "css/navi.css": "css/navi.css",
            "js/app.js": "app.js",
            "js/build-id.js": "build-id.js",
            "vendor/maplibre-gl.css": "vendor/maplibre-gl.css",
            "vendor/maplibre-gl.js": "vendor/maplibre-gl.js",
        }
        runtime = {legacy_keys[rel]: {"bytes": len(files[rel]), "sha256": sha(files[rel])} for rel in runtime_paths}
    catalog_data = files["data/catalog.json"]
    info = {
        "schemaVersion": 1,
        "buildId": "abc123abc123",
        "runtimeJs": runtime,
        "catalog": {"path": "data/catalog.json", "bytes": len(catalog_data), "sha256": sha(catalog_data)},
    }
    (root / "data/build-info.json").write_text(json.dumps(info), encoding="utf-8")
    (root / "data/build-info.json").chmod(0o644)
    return files, info

def run_verify(root: Path):
    return subprocess.run([sys.executable, str(VERIFY), str(root)], capture_output=True, text=True)

def test_vendor_css_is_required_and_old_and_new_keys_are_supported():
    for root_relative in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files, info = make_package(root, root_relative=root_relative)
            if root_relative:
                info["runtimeJs"].pop("vendor/maplibre-gl.css")
            else:
                info["runtimeJs"].pop("vendor/maplibre-gl.css")
            (root / "data/build-info.json").write_text(json.dumps(info), encoding="utf-8")
            result = run_verify(root)
            assert result.returncode == 1 and "vendor/maplibre-gl.css" in result.stdout, result.stdout + result.stderr
            info["runtimeJs"]["vendor/maplibre-gl.css"] = {
                "bytes": len(files["vendor/maplibre-gl.css"]),
                "sha256": sha(files["vendor/maplibre-gl.css"])
            }
            (root / "data/build-info.json").write_text(json.dumps(info), encoding="utf-8")
            result = run_verify(root)
            assert result.returncode == 0, result.stdout + result.stderr

def test_css_byte_change_changes_build_id():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        make_package(root, root_relative=True)
        first = GENERATOR.build_id(root)
        css = root / "vendor/maplibre-gl.css"
        css.write_bytes(css.read_bytes() + b" ")
        second = GENERATOR.build_id(root)
        assert first != second, (first, second)

def test_runtime_hash_drift_and_unreadable_files_fail():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        files, info = make_package(root)
        app = root / "js/app.js"
        app.write_bytes(b"console.log('changed');\n")
        result = run_verify(root)
        assert result.returncode == 1 and "js/app.js: differs from build-info" in result.stdout, result.stdout
        app.write_bytes(files["js/app.js"])
        app.chmod(0o600)
        result = run_verify(root)
        assert result.returncode == 1 and "not world-readable" in result.stdout, result.stdout

if __name__ == "__main__":
    test_vendor_css_is_required_and_old_and_new_keys_are_supported()
    test_css_byte_change_changes_build_id()
    test_runtime_hash_drift_and_unreadable_files_fail()
    print("PASS: build-info covers all pre-cached runtime assets; legacy keys; CSS changes BUILD_ID; hash/mode failures are rejected")
