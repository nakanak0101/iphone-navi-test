#!/usr/bin/env python3
"""Slim POI tag dictionaries to the keys consumed by the existing offline search runtime.

Usage: slim_poi.py <input.json[.gz]> <output.json.gz> [report.json]
The record shape is preserved; only unused keys inside each record's tags dictionary are removed.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import stat
import sys
import tempfile
from pathlib import Path

KEEP_TAGS = frozenset({
    "name", "alt_name", "brand", "official_name", "short_name", "old_name",
    "name:ja", "name:ja-Hira", "name:ja_kana", "operator",
    "addr:province", "addr:state", "addr:city", "addr:suburb", "addr:quarter",
    "addr:district", "addr:place", "addr:street", "addr:housenumber",
    "addr:postcode", "postcode",
})


def slim_record(record: dict) -> dict:
    tags = record.get("tags")
    result = {key: value for key, value in record.items() if key != "tags"}
    if isinstance(tags, dict):
        result["tags"] = {
            key: value for key, value in tags.items()
            if key in KEEP_TAGS and value not in ("", None)
            and not (key in record and record[key] == value)
        }
    elif "tags" in record:
        result["tags"] = tags
    return result


def read_json(path: Path) -> tuple[list, int]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rb") as stream:
        raw = stream.read()
    data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError("expected a JSON array of POI records")
    return data, len(raw)


def write_gzip_atomic(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = 0o644
    if path.exists():
        mode = stat.S_IMODE(path.stat().st_mode)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as raw_out:
            with gzip.GzipFile(filename="", mode="wb", fileobj=raw_out, compresslevel=9, mtime=0) as compressed:
                compressed.write(payload)
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    except Exception:
        try: os.unlink(temporary)
        except OSError: pass
        raise


def slim_file(source: Path, destination: Path) -> dict:
    records, before_bytes = read_json(source)
    slimmed = [slim_record(record) if isinstance(record, dict) else record for record in records]
    payload = json.dumps(slimmed, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    write_gzip_atomic(destination, payload)
    before_gzip = source.stat().st_size if source.suffix == ".gz" else None
    return {
        "records": len(records),
        "expandedBytesBefore": before_bytes,
        "expandedBytesAfter": len(payload),
        "expandedReductionPercent": round(100 * (1 - len(payload) / before_bytes), 1) if before_bytes else 0,
        "gzipBytesBefore": before_gzip,
        "gzipBytesAfter": destination.stat().st_size,
        "inputSha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "outputSha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
        "keptTagKeys": sorted(KEEP_TAGS),
        "schema": "existing POI record structure preserved; only unused tags removed",
    }


def main(argv: list[str]) -> None:
    if len(argv) not in (3, 4):
        raise SystemExit(__doc__)
    source, destination = Path(argv[1]), Path(argv[2])
    try:
        report = slim_file(source, destination)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        raise SystemExit(str(error)) from error
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if len(argv) == 4:
        Path(argv[3]).write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main(sys.argv)
