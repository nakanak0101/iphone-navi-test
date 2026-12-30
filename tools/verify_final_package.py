#!/usr/bin/env python3
"""Verify build-info metadata against the final extracted offline package."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import stat
from pathlib import Path

from generate_runtime_build_id import build_id as calculate_build_id

ROOT_RUNTIME = {"sw.js", "index.html", "css/navi.css", "manifest.webmanifest"}
ARRAY_RE = {
    "SHELL": re.compile(r"const\s+SHELL\s*=\s*\[(.*?)\];", re.S),
    "REQUIRED_RUNTIME": re.compile(r"const\s+REQUIRED_RUNTIME\s*=\s*\[(.*?)\];", re.S),
}
STRING_RE = re.compile(r'"([^"]+)"')

def fail(message: str) -> None:
    raise ValueError(message)

def safe_child(root: Path, relative: str) -> Path:
    path = (root / relative).resolve()
    if path != root and root not in path.parents:
        fail("path escapes package root: " + relative)
    return path

def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def precache_runtime_paths(root: Path) -> set[str]:
    sw = (root / "sw.js").read_text(encoding="utf-8")
    paths = set()
    for name, pattern in ARRAY_RE.items():
        match = pattern.search(sw)
        if not match:
            fail("Could not find " + name + " in sw.js")
        for raw in STRING_RE.findall(match.group(1)):
            rel = raw.removeprefix("./").replace("\\", "/")
            if rel in ("", ".") or rel.startswith(("data/", "assets/")):
                continue
            if not safe_child(root, rel).is_file():
                fail("precache runtime asset missing: " + rel)
            paths.add(rel)
    return paths

def expected_runtime_paths(root: Path) -> set[str]:
    js = {p.relative_to(root).as_posix() for p in root.rglob("*.js")
          if p.is_file() and not p.relative_to(root).as_posix().startswith(("data/", "assets/"))}
    return js | ROOT_RUNTIME | precache_runtime_paths(root)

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
        fail("build-info or catalog is missing")
    info = json.loads(info_path.read_text(encoding="utf-8"))
    if not isinstance(info, dict):
        fail("build-info must be a JSON object")

    build_id = info.get("buildId")
    if not isinstance(build_id, str) or not re.fullmatch(r"[0-9a-f]{12}", build_id):
        fail("build-info buildId must be 12 lowercase hex characters")
    sw = (root / "sw.js").read_text(encoding="utf-8")
    build_js = (root / "js/build-id.js").read_text(encoding="utf-8")
    sw_match = re.search(r'const BUILD_ID = "([0-9a-f]{12})";', sw)
    js_match = re.search(r'window\.NAVI_BUILD_ID\s*=\s*"([0-9a-f]{12})"', build_js)
    if not sw_match or not js_match or sw_match.group(1) != build_id or js_match.group(1) != build_id:
        fail("BUILD_ID mismatch between build-info, sw.js and js/build-id.js")
    if 'const CACHE = "iphone-navi-shell-" + (BUILD_ID' not in sw:
        fail("SW cache name is not derived from BUILD_ID")
    if calculate_build_id(root) != build_id:
        fail("BUILD_ID does not match current SHELL/REQUIRED_RUNTIME content")

    runtime = info.get("runtimeJs")
    if not isinstance(runtime, dict):
        fail("runtimeJs must be an object")
    expected = expected_runtime_paths(root)
    actual = set(runtime)
    if expected != actual:
        fail(f"runtimeJs inventory mismatch; missing={sorted(expected-actual)}; extra={sorted(actual-expected)}")
    for rel, record in runtime.items():
        path = safe_child(root, rel)
        if not path.is_file():
            fail("runtime asset missing: " + rel)
        data = path.read_bytes()
        if not isinstance(record, dict):
            fail("runtime record must be an object: " + rel)
        if record.get("bytes") != len(data):
            fail("runtime byte count mismatch: " + rel)
        if record.get("sha256") != sha256(data):
            fail("runtime SHA-256 mismatch: " + rel)

    extra_files = info.get("extraFiles", {})
    if not isinstance(extra_files, dict):
        fail("extraFiles must be an object")
    for rel, record in sorted(extra_files.items()):
        if not isinstance(rel, str) or not isinstance(record, dict):
            fail("invalid extraFiles entry")
        path = safe_child(root, rel.removeprefix("./").replace(chr(92), "/"))
        if not path.is_file():
            fail("extra file missing: " + rel)
        data = path.read_bytes()
        if record.get("bytes") != len(data) or record.get("sha256") != sha256(data):
            fail("extra file size/hash mismatch: " + rel)

    catalog_data = catalog_path.read_bytes()
    catalog_record = info.get("catalog")
    if not isinstance(catalog_record, dict):
        fail("build-info catalog record missing")
    if catalog_record.get("path") != "data/catalog.json":
        fail("build-info catalog path mismatch")
    if catalog_record.get("bytes") != len(catalog_data):
        fail("catalog byte count mismatch")
    if catalog_record.get("sha256") != sha256(catalog_data):
        fail("catalog SHA-256 mismatch")
    catalog = json.loads(catalog_data.decode("utf-8"))
    regions = catalog.get("regions")
    if not isinstance(regions, dict):
        fail("catalog.regions must be an object")

    chunk_count = 0
    for region_id, region in regions.items():
        if not isinstance(region, dict):
            fail("catalog region must be object: " + region_id)
        for entry in region.get("files", []):
            name = entry.get("name")
            if not isinstance(name, str):
                fail("catalog file entry missing name: " + region_id)
            rel = f"data/regions/{region_id}/{name}"
            path = safe_child(root, rel)
            if not path.is_file():
                fail("catalog asset missing: " + rel)
            data = path.read_bytes()
            if entry.get("bytes") != len(data) or entry.get("sha256") != sha256(data):
                fail("catalog asset size/hash mismatch: " + rel)

            chunks = entry.get("sha256Chunks")
            chunk_size = entry.get("sha256ChunkBytes")
            if chunks is not None or chunk_size is not None:
                if not isinstance(chunks, list) or not isinstance(chunk_size, int) or chunk_size <= 0:
                    fail("invalid PMTiles chunk metadata: " + rel)
                actual_chunks = [
                    sha256(data[offset:offset + chunk_size])
                    for offset in range(0, len(data), chunk_size)
                ]
                if chunks != actual_chunks:
                    fail("PMTiles chunk SHA-256 mismatch: " + rel)
                chunk_count += len(actual_chunks)

    for path in root.rglob("*"):
        if path.is_symlink():
            fail("symlink not allowed: " + path.relative_to(root).as_posix())
        if path.is_file() and not (stat.S_IMODE(path.stat().st_mode) & stat.S_IROTH):
            fail("file is not others-readable: " + path.relative_to(root).as_posix())

    verify_provenance(info)

    return {
        "buildId": build_id,
        "runtimeFiles": len(runtime),
        "catalogBytes": len(catalog_data),
        "pmtilesChunks": chunk_count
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
