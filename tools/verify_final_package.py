#!/usr/bin/env python3
"""Verify build-info metadata against the final extracted offline package."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import stat
from pathlib import Path
from urllib.parse import urlparse

REQUIRED_RUNTIME = {"sw.js", "index.html", "css/navi.css", "manifest.webmanifest"}

def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def fail(message: str) -> None:
    raise ValueError(message)

def verify(root: Path) -> dict:
    info_path = root / "data/build-info.json"
    if not info_path.is_file():
        fail("data/build-info.json is missing")
    info = json.loads(info_path.read_text(encoding="utf-8"))
    if not isinstance(info, dict):
        fail("build-info must be a JSON object")

    build_id = info.get("buildId")
    if not isinstance(build_id, str) or not re.fullmatch(r"[0-9a-f]{12}", build_id):
        fail("build-info buildId must be 12 lowercase hex characters")
    sw = (root / "sw.js").read_text(encoding="utf-8")
    build_js = (root / "js/build-id.js").read_text(encoding="utf-8")
    sw_id = re.search(r'const BUILD_ID = "([0-9a-f]{12})";', sw)
    js_id = re.search(r'window\.NAVI_BUILD_ID\s*=\s*"([0-9a-f]{12})"', build_js)
    if not sw_id or not js_id or sw_id.group(1) != build_id or js_id.group(1) != build_id:
        fail("BUILD_ID mismatch between build-info, sw.js and js/build-id.js")
    if 'const CACHE = "iphone-navi-shell-" + (BUILD_ID' not in sw:
        fail("SW cache name is not derived from BUILD_ID")

    runtime = info.get("runtimeJs")
    if not isinstance(runtime, dict):
        fail("runtimeJs must be an object")
    expected = {p.relative_to(root).as_posix() for p in root.rglob("*.js") if p.is_file()}
    expected |= REQUIRED_RUNTIME
    actual = set(runtime)
    if expected != actual:
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        fail(f"runtimeJs inventory mismatch; missing={missing}; extra={extra}")

    for rel, record in runtime.items():
        path = root / rel
        if not path.is_file():
            fail("runtime asset missing: " + rel)
        data = path.read_bytes()
        if not isinstance(record, dict):
            fail("runtimeJs record must be object: " + rel)
        if record.get("bytes") != len(data):
            fail(f"runtime byte count mismatch: {rel}")
        if record.get("sha256") != hashlib.sha256(data).hexdigest():
            fail(f"runtime SHA-256 mismatch: {rel}")

    catalog_path = root / "data/catalog.json"
    catalog_record = info.get("catalog")
    if not catalog_path.is_file() or not isinstance(catalog_record, dict):
        fail("catalog record or data/catalog.json missing")
    catalog_bytes = catalog_path.read_bytes()
    if catalog_record.get("path") != "data/catalog.json":
        fail("catalog path mismatch")
    if catalog_record.get("bytes") != len(catalog_bytes):
        fail("catalog byte count mismatch")
    if catalog_record.get("sha256") != hashlib.sha256(catalog_bytes).hexdigest():
        fail("catalog SHA-256 mismatch")

    catalog = json.loads(catalog_bytes.decode("utf-8"))
    regions = catalog.get("regions")
    if not isinstance(regions, dict):
        fail("catalog.regions must be an object")
    chunk_checks = 0
    for region_id, region in regions.items():
        if not isinstance(region, dict) or region.get("status") != "ready":
            continue
        files = region.get("files", [])
        if not isinstance(files, list):
            fail(f"catalog files must be an array: {region_id}")
        for record in files:
            if not isinstance(record, dict):
                fail(f"catalog file entry must be object: {region_id}")
            url = record.get("url")
            if not isinstance(url, str):
                fail(f"catalog URL missing: {region_id}")
            parsed = urlparse(url)
            if parsed.scheme or parsed.netloc or parsed.query or parsed.fragment:
                fail(f"catalog URL must be a local relative path: {url}")
            rel = parsed.path.removeprefix("./")
            path = (root / rel).resolve()
            if path != root and root not in path.parents:
                fail(f"catalog path escapes package: {url}")
            if not path.is_file():
                fail(f"catalog asset missing: {rel}")
            data = path.read_bytes()
            if record.get("bytes") != len(data):
                fail(f"catalog byte count mismatch: {rel}")
            if record.get("sha256") != hashlib.sha256(data).hexdigest():
                fail(f"catalog SHA-256 mismatch: {rel}")
            chunks = record.get("sha256Chunks")
            chunk_size = record.get("sha256ChunkBytes")
            if chunks is not None or chunk_size is not None:
                if not isinstance(chunks, list) or not isinstance(chunk_size, int) or chunk_size <= 0:
                    fail(f"invalid PMTiles chunk metadata: {rel}")
                actual_chunks = []
                with path.open("rb") as stream:
                    while True:
                        part = stream.read(chunk_size)
                        if not part:
                            break
                        actual_chunks.append(hashlib.sha256(part).hexdigest())
                if actual_chunks != chunks:
                    fail(f"PMTiles chunk SHA-256 mismatch: {rel}")
                chunk_checks += len(chunks)

    for path in root.rglob("*"):
        if path.is_symlink():
            fail("symlink not allowed in final package: " + path.relative_to(root).as_posix())
        if path.is_file():
            mode = stat.S_IMODE(path.stat().st_mode)
            if not (mode & stat.S_IROTH):
                fail("file is not others-readable: " + path.relative_to(root).as_posix())

    for field in ("githubSha", "prHeadSha", "baseSha", "event", "runId", "runAttempt"):
        value = info.get(field)
        if not isinstance(value, str) or not value:
            fail(f"build-info metadata field missing: {field}")
    return {
        "buildId": build_id,
        "runtimeFiles": len(runtime),
        "catalogBytes": len(catalog_bytes),
        "pmtilesChunks": chunk_checks
    }

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("package_dir", type=Path)
    args = parser.parse_args()
    try:
        result = verify(args.package_dir)
    except Exception as error:
        raise SystemExit("FAIL: " + str(error)) from error
    print("PASS: " + json.dumps(result, ensure_ascii=False, sort_keys=True))

if __name__ == "__main__":
    main()
