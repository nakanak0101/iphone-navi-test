#!/usr/bin/env python3
"""Measure offline payload sizes without loading decompressed files into memory."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys
from typing import Any


def measure_gzip(path: Path, chunk_size: int = 1024 * 1024) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Missing gzip payload: {path}")
    compressed = path.stat().st_size
    decompressed = 0
    with gzip.open(path, "rb") as stream:
        while True:
            chunk = stream.read(chunk_size)
            if not chunk:
                break
            decompressed += len(chunk)
    ratio = (decompressed / compressed) if compressed else None
    return {
        "file": path.name,
        "compressedBytes": compressed,
        "decompressedBytes": decompressed,
        "expansionRatio": round(ratio, 3) if ratio is not None else None,
        "verified": True,
    }



def sha256_file(path: Path, chunk_size: int = 4 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_chunks(path: Path, chunk_size: int = 4 * 1024 * 1024) -> list[str]:
    hashes = []
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(chunk_size), b""):
            hashes.append(hashlib.sha256(chunk).hexdigest())
    return hashes

def build_report(region_dir: Path) -> dict[str, Any]:
    build_report_path = region_dir / "build-report.json"
    if not build_report_path.is_file():
        raise FileNotFoundError(f"Missing build report: {build_report_path}")
    build = json.loads(build_report_path.read_text(encoding="utf-8"))
    files = {
        "routing": region_dir / f'{build["region"]}-routing.json.gz',
        "poi": region_dir / f'{build["region"]}-poi.json.gz',
        "addresses": region_dir / f'{build["region"]}-addresses.json.gz',
    }
    payloads = {key: measure_gzip(path) for key, path in files.items()}
    pmtiles = region_dir / f'{build["region"]}.pmtiles'
    if not pmtiles.is_file():
        raise FileNotFoundError(f"Missing PMTiles payload: {pmtiles}")
    payloads["pmtiles"] = {
        "file": pmtiles.name,
        "compressedBytes": pmtiles.stat().st_size,
        "decompressedBytes": None,
        "expansionRatio": None,
        "verified": True,
        "sha256": sha256_file(pmtiles),
        "sha256ChunkBytes": 4 * 1024 * 1024,
        "sha256Chunks": sha256_chunks(pmtiles),
        "note": "Full-file SHA-256 is streamed during build; per-chunk hashes permit incremental client verification without allocating a full archive ArrayBuffer.",
    }
    return {
        "region": build.get("region"),
        "nodes": build.get("nodes"),
        "directedEdges": build.get("directedEdges"),
        "pois": build.get("pois"),
        "payloads": payloads,
        "routingJsonBytes": payloads["routing"]["decompressedBytes"],
        "note": "Streaming gzip integrity/size measurement only; not a JavaScript heap or iPhone memory measurement.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region-dir", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = build_report(args.region_dir)
    rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
