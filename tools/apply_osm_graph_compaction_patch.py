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

    # Some V1.6.2 source variants already omit segment bounds but still retain
    # redundant node x/y coordinates. Treat each independently and fail only
    # when neither target can be found or when a target is duplicated.
    changes = 0
    if NODE_OLD in source:
        if source.count(NODE_OLD) != 1:
            raise ValueError("Expected exactly one redundant node x/y field initializer")
        source = source.replace(NODE_OLD, NODE_NEW, 1)
        changes += 1
    elif NODE_NEW not in source:
        raise ValueError("Node coordinate initializer is neither known old nor known compact form")

    if SEGMENT_OLD in source:
        if source.count(SEGMENT_OLD) != 1:
            raise ValueError("Expected exactly one unused segment bounding-box initializer")
        source = source.replace(SEGMENT_OLD, SEGMENT_NEW, 1)
        changes += 1
    elif SEGMENT_NEW not in source:
        raise ValueError("Segment initializer is neither known old nor known compact form")

    if changes == 0:
        return source
    return source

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
