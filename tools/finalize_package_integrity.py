#!/usr/bin/env python3
"""Finalize Chiba catalog integrity metadata without expanding large files."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

CHUNK_BYTES = 4 * 1024 * 1024


def hashes(path: Path):
    full = hashlib.sha256()
    chunks = []
    size = 0
    with path.open("rb") as stream:
        while block := stream.read(CHUNK_BYTES):
            full.update(block)
            chunks.append(hashlib.sha256(block).hexdigest())
            size += len(block)
    return size, full.hexdigest(), chunks


def finalize(region_dir: Path, catalog_path: Path, source_commit: str = "", run_id: str = "", run_attempt: str = ""):
    report_path = region_dir / "build-report.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    region = report["region"]
    pmtiles = region_dir / f"{region}.pmtiles"
    if not pmtiles.is_file():
        raise FileNotFoundError(pmtiles)
    size, digest, chunks = hashes(pmtiles)

    def update(entries):
        for entry in entries:
            if entry.get("name") == pmtiles.name or entry.get("key") == region:
                entry["bytes"] = size
                entry["sha256"] = digest
                entry["sha256ChunkBytes"] = CHUNK_BYTES
                entry["sha256Chunks"] = chunks
                return True
        return False

    if not update(report.get("files", [])):
        raise ValueError("PMTiles entry not found in build-report files")
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    package = catalog.get("regions", {}).get(region)
    if not package or not update(package.get("files", [])):
        raise ValueError("PMTiles entry not found in catalog")

    report["packageBuild"] = {
        "sourceCommit": source_commit,
        "workflowRunId": run_id,
        "runAttempt": run_attempt,
        "pmtilesIntegrity": "sha256+4MiB-chunks",
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
    catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
    return {"bytes": size, "sha256": digest, "chunks": len(chunks), "chunkBytes": CHUNK_BYTES}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region-dir", required=True, type=Path)
    parser.add_argument("--catalog", required=True, type=Path)
    parser.add_argument("--source-commit", default="")
    parser.add_argument("--run-id", default="")
    parser.add_argument("--run-attempt", default="")
    args = parser.parse_args()
    print(json.dumps(finalize(args.region_dir, args.catalog, args.source_commit, args.run_id, args.run_attempt), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
