#!/usr/bin/env python3
"""Include SHA-256 for every regional payload, including PMTiles archives."""
from __future__ import annotations

import argparse
from pathlib import Path

OLD = 'if p.suffix!=".pmtiles":entry["sha256"]=sha256(p)'
NEW = 'entry["sha256"]=sha256(p)'


def apply(app_dir: Path) -> None:
    builder = app_dir / "tools/build_region.py"
    if not builder.is_file():
        raise SystemExit(f"Regional builder not found: {builder}")
    source = builder.read_text(encoding="utf-8")
    if OLD not in source and source.count(NEW) == 1 and "def build_region" in source:
        print("Catalog integrity patch already present")
        return
    count = source.count(OLD)
    if count != 1:
        raise SystemExit(
            "Catalog integrity patch anchor mismatch in "
            f"{builder}: expected 1, found {count}"
        )
    updated = source.replace(OLD, NEW, 1)
    if OLD in updated or updated.count(NEW) != 1:
        raise SystemExit("Catalog integrity patch verification failed")
    builder.write_text(updated, encoding="utf-8")
    print("Applied complete regional-file SHA-256 patch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", required=True, type=Path)
    apply(parser.parse_args().app_dir.resolve())
