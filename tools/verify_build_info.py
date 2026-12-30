#!/usr/bin/env python3
"""Verify build-info coverage against the final extracted offline package.

Accepts both root-relative runtimeJs keys (for example js/app.js and
vendor/maplibre-gl.css) and the older bare-js-name layout (for example app.js).
Run this against the unpacked final ZIP, immediately before artifact upload.
"""
from __future__ import annotations

import hashlib
import json
import re
import stat
import sys

from generate_runtime_build_id import build_id as calculate_build_id
from pathlib import Path

ARRAY_RE = {
    "SHELL": re.compile(r"const\s+SHELL\s*=\s*\[(.*?)\];", re.S),
    "REQUIRED_RUNTIME": re.compile(r"const\s+REQUIRED_RUNTIME\s*=\s*\[(.*?)\];", re.S),
}
STRING_RE = re.compile(r'"([^"]+)"')
ROOT_RUNTIME = {"sw.js", "index.html", "css/navi.css", "manifest.webmanifest"}

def fail(message: str) -> None:
    raise ValueError(message)

def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def worker_array(source: str, name: str) -> list[str]:
    match = ARRAY_RE[name].search(source)
    if not match:
        fail("could not find " + name + " in sw.js")
    return [item.replace("\\", "/") for item in STRING_RE.findall(match.group(1))]

def normalize_precache_path(raw: str) -> str | None:
    relative = raw.removeprefix("./").replace("\\", "/")
    if relative in ("", "."):
        return None
    if relative.startswith(("data/", "assets/")):
        return None
    return relative

def precache_runtime_paths(root: Path) -> set[str]:
    sw_path = root / "sw.js"
    if not sw_path.is_file():
        fail("sw.js is missing")
    source = sw_path.read_text(encoding="utf-8")
    paths = set()
    for array_name in ("SHELL", "REQUIRED_RUNTIME"):
        for raw in worker_array(source, array_name):
            relative = normalize_precache_path(raw)
            if relative is not None:
                paths.add(relative)
    return paths

def resolve_runtime_key(root: Path, name: str) -> str:
    relative = name.removeprefix("./").replace("\\", "/")
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts:
        fail("unsafe runtimeJs key: " + name)
    if "/" in relative:
        return relative
    root_candidate = root / relative
    js_candidate = root / "js" / relative
    if root_candidate.is_file() and not js_candidate.is_file():
        return relative
    return "js/" + relative

def safe_child(root: Path, relative: str) -> Path:
    path = (root / relative).resolve()
    if path != root.resolve() and root.resolve() not in path.parents:
        fail("path escapes package root: " + relative)
    return path

def verify_provenance(info: dict) -> None:
    event = info.get("event")
    for key in ("githubSha", "event", "runId", "runAttempt", "integrationHead",
                "parentArtifactRunId", "sourceCommit"):
        value = info.get(key)
        if not isinstance(value, str) or not value:
            fail("build-info provenance field missing: " + key)
    sha40 = re.compile(r"[0-9a-f]{40}")
    for key in ("githubSha", "integrationHead", "sourceCommit"):
        if not sha40.fullmatch(info[key]):
            fail("build-info provenance SHA invalid: " + key)
    if not info["parentArtifactRunId"].isdigit():
        fail("parentArtifactRunId must be a numeric workflow run id")

    if event == "push":
        if info.get("prHeadSha") is not None or info.get("baseSha") is not None:
            fail("push event must not contain prHeadSha/baseSha")
    elif event == "pull_request":
        for key in ("prHeadSha", "baseSha"):
            if not isinstance(info.get(key), str) or not sha40.fullmatch(info[key]):
                fail("pull_request event requires valid " + key)

    included = info.get("includedPrs")
    if not isinstance(included, list) or not included:
        fail("includedPrs must be a non-empty array")
    numbers, commits = set(), set()
    for item in included:
        if not isinstance(item, dict):
            fail("includedPrs entries must be objects")
        number, commit = item.get("number"), item.get("headCommit")
        if not isinstance(number, int) or number <= 0 or number in numbers:
            fail("includedPrs contains an invalid or duplicate PR number")
        if not isinstance(commit, str) or not sha40.fullmatch(commit) or commit in commits:
            fail("includedPrs contains an invalid or duplicate commit")
        numbers.add(number)
        commits.add(commit)
    source_run = info.get("sourceArtifactRunId")
    if source_run is not None and str(source_run) != info["parentArtifactRunId"]:
        fail("sourceArtifactRunId must match parentArtifactRunId")

def verify(root: Path) -> dict:
    info_path = root / "data/build-info.json"
    catalog_path = root / "data/catalog.json"
    if not info_path.is_file() or not catalog_path.is_file():
        fail("build-info.json or catalog.json is missing")
    info = json.loads(info_path.read_text(encoding="utf-8"))
    if not isinstance(info, dict):
        fail("build-info.json must contain an object")

    sw_path = root / "sw.js"
    build_js_path = root / "js/build-id.js"
    if not build_js_path.is_file():
        fail("js/build-id.js is missing")
    sw = sw_path.read_text(encoding="utf-8")
    build_js = build_js_path.read_text(encoding="utf-8")
    sw_match = re.search(r'const BUILD_ID\s*=\s*"([0-9a-f]{12})";', sw)
    js_match = re.search(r'window\.NAVI_BUILD_ID\s*=\s*"([0-9a-f]{12})"', build_js)
    info_build_id = info.get("buildId")
    if not isinstance(info_build_id, str) or not re.fullmatch(r"[0-9a-f]{12}", info_build_id):
        fail("build-info buildId must be 12 lowercase hexadecimal characters")
    if not sw_match or not js_match:
        fail("BUILD_ID declaration missing or invalid in sw.js/js/build-id.js")
    values = {
        "sw.js": sw_match.group(1),
        "js/build-id.js": js_match.group(1),
        "data/build-info.json": info_build_id,
    }
    if len(set(values.values())) != 1:
        fail("BUILD_ID differs: " + ", ".join(f"{key}={value}" for key, value in values.items()))
    if 'const CACHE = "iphone-navi-shell-" + (BUILD_ID' not in sw:
        fail("Service Worker cache name is not derived from BUILD_ID")
    expected_build_id = calculate_build_id(root)
    if expected_build_id != info_build_id:
        fail("BUILD_ID does not match the current SHELL/REQUIRED_RUNTIME content")

    runtime = info.get("runtimeJs")
    if not isinstance(runtime, dict):
        fail("runtimeJs must be an object")
    listed = {}
    for name, record in runtime.items():
        if not isinstance(name, str) or not isinstance(record, dict):
            fail("invalid runtimeJs entry")
        relative = resolve_runtime_key(root, name)
        if relative in listed:
            fail("duplicate runtimeJs path after legacy normalization: " + relative)
        listed[relative] = record

    for relative, record in sorted(listed.items()):
        path = safe_child(root, relative)
        if not path.is_file():
            fail(relative + ": listed in build-info but missing")
        data_size = path.stat().st_size
        data_hash = sha256_file(path)
        if record.get("bytes") != data_size or record.get("sha256") != data_hash:
            fail(relative + ": differs from build-info")

    extra_files = info.get("extraFiles", {})
    if not isinstance(extra_files, dict):
        fail("extraFiles must be an object")
    for name, record in sorted(extra_files.items()):
        if not isinstance(name, str) or not isinstance(record, dict):
            fail("invalid extraFiles entry")
        relative = name.removeprefix("./").replace(chr(92), "/")
        path = safe_child(root, relative)
        if not path.is_file():
            fail(relative + ": listed in extraFiles but missing")
        if record.get("bytes") != path.stat().st_size or record.get("sha256") != sha256_file(path):
            fail(relative + ": differs from build-info extraFiles")

    js_files = {
        path.relative_to(root).as_posix()
        for path in (root / "js").glob("*.js")
        if path.is_file()
    }
    missing_js = sorted(js_files - set(listed))
    if missing_js:
        fail("JavaScript files missing from runtimeJs: " + ", ".join(missing_js))

    precache = precache_runtime_paths(root)
    missing_precache = sorted(precache - set(listed))
    if missing_precache:
        fail("precache files missing from runtimeJs: " + ", ".join(missing_precache))

    catalog_data = catalog_path.read_bytes()
    catalog_record = info.get("catalog")
    if not isinstance(catalog_record, dict):
        fail("build-info catalog record missing")
    if catalog_record.get("path") != "data/catalog.json":
        fail("build-info catalog path mismatch")
    if catalog_record.get("bytes") != len(catalog_data):
        fail("catalog byte count mismatch")
    if catalog_record.get("sha256") != hashlib.sha256(catalog_data).hexdigest():
        fail("catalog SHA-256 mismatch")

    catalog = json.loads(catalog_data.decode("utf-8"))
    regions = catalog.get("regions")
    if not isinstance(regions, dict):
        fail("catalog.regions must be an object")
    chunk_count = 0
    for region_id, region in regions.items():
        if not isinstance(region, dict):
            fail("catalog region must be object: " + str(region_id))
        for entry in region.get("files", []):
            name = entry.get("name")
            if not isinstance(name, str):
                fail("catalog file entry missing name: " + str(region_id))
            relative = f"data/regions/{region_id}/{name}"
            path = safe_child(root, relative)
            if not path.is_file():
                fail(relative + ": listed in catalog but missing")
            if path.stat().st_size != entry.get("bytes") or sha256_file(path) != entry.get("sha256"):
                fail(relative + ": differs from catalog")
            chunks = entry.get("sha256Chunks")
            chunk_size = entry.get("sha256ChunkBytes")
            if chunks is not None or chunk_size is not None:
                if not isinstance(chunks, list) or not isinstance(chunk_size, int) or chunk_size <= 0:
                    fail(relative + ": invalid chunk hash metadata")
                actual = []
                with path.open("rb") as stream:
                    while True:
                        block = stream.read(chunk_size)
                        if not block:
                            break
                        actual.append(hashlib.sha256(block).hexdigest())
                if actual != chunks:
                    fail(relative + ": PMTiles chunk hashes differ")
                chunk_count += len(actual)

    verify_provenance(info)

    file_count = 0
    for path in root.rglob("*"):
        if path.is_symlink():
            fail("symlink not allowed: " + path.relative_to(root).as_posix())
        if path.is_file():
            file_count += 1
            mode = stat.S_IMODE(path.stat().st_mode)
            if not (mode & stat.S_IROTH):
                fail(path.relative_to(root).as_posix() + ": not world-readable (mode " + oct(mode) + ")")

    return {
        "buildId": info_build_id,
        "runtimeFiles": len(listed),
        "precacheFiles": len(precache),
        "catalogBytes": len(catalog_data),
        "pmtilesChunks": chunk_count,
        "packageFiles": file_count,
    }

def main(argv: list[str]) -> None:
    if len(argv) != 2:
        raise SystemExit(__doc__)
    try:
        result = verify(Path(argv[1]))
    except Exception as error:
        raise SystemExit("FAIL: " + str(error)) from error
    print("PASS: " + json.dumps(result, ensure_ascii=False, sort_keys=True))

if __name__ == "__main__":
    main(sys.argv)
