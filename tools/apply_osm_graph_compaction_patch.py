#!/usr/bin/env python3
"""Drop redundant fields from the production OSM graph without changing routing."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

NODE_OLD = "nodes[id] = { id, lon, lat, x: lon, y: lat };"
NODE_NEW = "nodes[id] = { id, lon, lat };"
SEGMENT_OLD = "const segment = { from: source.from, to: source.to, edge, minLon, maxLon, minLat, maxLat };"
SEGMENT_NEW = "const segment = { from: source.from, to: source.to, edge };"

def patch_text(source: str) -> str:
    node_done = NODE_NEW in source
    segment_done = SEGMENT_NEW in source
    if node_done != segment_done:
        raise ValueError("OSM graph compaction patch is only partially applied")
    if node_done:
        if NODE_OLD in source or SEGMENT_OLD in source:
            raise ValueError("OSM graph compaction patch contains mixed old/new forms")
        return source
    if source.count(NODE_OLD) != 1:
        raise ValueError("Expected exactly one redundant node x/y field initializer")
    if source.count(SEGMENT_OLD) != 1:
        raise ValueError("Expected exactly one unused segment bounding-box initializer")
    return source.replace(NODE_OLD, NODE_NEW, 1).replace(SEGMENT_OLD, SEGMENT_NEW, 1)

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    app = parser.parse_args().app_dir.resolve()
    target = app / "js" / "osm-graph.js"
    if not target.is_file():
        raise FileNotFoundError(f"OSM graph module not found: {target}")
    original = target.read_text(encoding="utf-8")
    patched = patch_text(original)
    if patched != original:
        target.write_text(patched, encoding="utf-8", newline="\n")
        print("Removed redundant OSM node coordinates and unused segment bounds")
    else:
        print("OSM graph compaction patch already applied")
    return 0

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
