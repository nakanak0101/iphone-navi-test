#!/usr/bin/env python3
"""Drop redundant fields from the production OSM graph without changing routing."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

NODE_OLD = "nodes[id] = { id, lon, lat, x: lon, y: lat };"
NODE_NEW = "nodes[id] = { id, lon, lat };"
SEGMENT_FOR_EAGER_OLD = "const segment = { from: source.from, to: source.to, edge, minLon, maxLon, minLat, maxLat };"
SEGMENT_FOR_EAGER_NEW = "const segment = { from: source.from, to: source.to, edge };"
SEGMENT_FOR_LAZY_OLD = "const segment = { from, to: edge.to, edge, minLon, maxLon, minLat, maxLat };"
SEGMENT_FOR_LAZY_NEW = "const segment = { from, to: edge.to, edge };"

def patch_text(source: str) -> str:
    old_node_count = source.count(NODE_OLD)
    new_node_count = source.count(NODE_NEW)
    if old_node_count > 1 or new_node_count > 1 or (old_node_count and new_node_count):
        raise ValueError("OSM graph node compaction source is duplicated or mixed")

    segment_forms = (
        (SEGMENT_FOR_EAGER_OLD, SEGMENT_FOR_EAGER_NEW),
        (SEGMENT_FOR_LAZY_OLD, SEGMENT_FOR_LAZY_NEW),
    )
    present = [(old, new) for old, new in segment_forms if old in source or new in source]
    if len(present) != 1:
        raise ValueError("Expected exactly one known eager or lazy segment initializer")
    old_segment, new_segment = present[0]
    if source.count(old_segment) > 1 or source.count(new_segment) > 1 or (
        old_segment in source and new_segment in source
    ):
        raise ValueError("OSM graph segment initializer is duplicated or mixed")

    node_is_old = old_node_count == 1
    node_is_new = new_node_count == 1
    segment_is_old = old_segment in source
    segment_is_new = new_segment in source
    if node_is_new and segment_is_new:
        return source
    # The production V1.6.2 archive has a supported variant whose segment
    # already omits the unused bounding-box fields. Compact only its node
    # record rather than rejecting a source that is already partly optimized.
    if node_is_old and segment_is_new:
        return source.replace(NODE_OLD, NODE_NEW, 1)
    if node_is_old and segment_is_old:
        return source.replace(NODE_OLD, NODE_NEW, 1).replace(old_segment, new_segment, 1)
    raise ValueError("OSM graph compaction patch is only partially applied or source is unknown")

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
