#!/usr/bin/env python3
"""Verify runtime JS hashes, offline catalog files, PMTiles chunk hashes and file modes."""
from __future__ import annotations

import hashlib
import json
import os
import stat
import sys
from pathlib import Path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_child(root: Path, relative: str) -> Path:
    path = (root / relative).resolve()
    if path != root and root not in path.parents:
        raise ValueError("catalog path escapes package root: " + relative)
    return path


def verify(root: Path) -> list[str]:
    problems: list[str] = []
    info_path = root / "data" / "build-info.json"
    catalog_path = root / "data" / "catalog.json"
    try:
        info = json.loads(info_path.read_text(encoding="utf-8"))
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return ["cannot read build-info/catalog: " + str(error)]

    runtime = info.get("runtimeJs", {})
    js_dir = root / "js"
    for name, record in sorted(runtime.items()):
        try:
            path = safe_child(root, "js/" + name)
            if not path.is_file():
                problems.append(f"js/{name}: listed in build-info but missing")
                continue
            size = path.stat().st_size
            digest = sha256_file(path)
            if size != record.get("bytes") or digest != record.get("sha256"):
                problems.append(f"js/{name}: differs from build-info (recorded {record.get('sha256')}/{record.get('bytes')}, shipped {digest}/{size})")
        except (OSError, ValueError) as error:
            problems.append(f"js/{name}: {error}")
    disk_js = {path.name for path in js_dir.glob("*.js") if path.is_file()}
    for name in sorted(disk_js - set(runtime)):
        problems.append(f"js/{name}: shipped but not listed in build-info")

    for region, region_info in catalog.get("regions", {}).items():
        for entry in region_info.get("files", []):
            name = entry.get("name")
            if not isinstance(name, str):
                problems.append(f"{region}: catalog entry has no filename")
                continue
            relative = f"data/regions/{region}/{name}"
            try:
                path = safe_child(root, relative)
                if not path.is_file():
                    problems.append(f"{name}: listed in catalog but missing")
                    continue
                size = path.stat().st_size
                digest = sha256_file(path)
                if size != entry.get("bytes") or digest != entry.get("sha256"):
                    problems.append(f"{name}: differs from catalog")
                    continue
                chunk_size = entry.get("sha256ChunkBytes")
                chunk_hashes = entry.get("sha256Chunks")
                if chunk_hashes and chunk_size:
                    with path.open("rb") as stream:
                        for index, expected in enumerate(chunk_hashes):
                            actual = hashlib.sha256(stream.read(chunk_size)).hexdigest()
                            if actual != expected:
                                problems.append(f"{name}: chunk {index} hash differs")
                                break
            except (OSError, ValueError) as error:
                problems.append(f"{name}: {error}")

    for directory, _, filenames in os.walk(root):
        for name in filenames:
            path = Path(directory) / name
            mode = stat.S_IMODE(path.stat().st_mode)
            if not mode & stat.S_IROTH:
                problems.append(f"{path.relative_to(root)}: not world-readable (mode {oct(mode)})")
    return problems


def main(argv: list[str]) -> None:
    if len(argv) != 2:
        raise SystemExit("Usage: verify_build_info.py <package_dir>")
    root = Path(argv[1]).resolve()
    problems = verify(root)
    if problems:
        print("FAIL:")
        for problem in problems:
            print(" -", problem)
        raise SystemExit(1)
    print("PASS: build-info, catalog (including PMTiles chunk hashes) and file modes match")


if __name__ == "__main__":
    main(sys.argv)
