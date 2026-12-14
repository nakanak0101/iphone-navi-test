#!/usr/bin/env python3
"""Build OSM node/segment spatial indexes only when a spatial query first needs them."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys


DECLARATION = (
    "const nodes = Object.create(null), adjacency = Object.create(null), "
    "spatial = Object.create(null), segments = Object.create(null), segmentSize = 0.005;"
)
NODE_INDEX_BLOCK = (
    "      const key = cellKey(lon, lat, segmentSize);\n"
    "      (spatial[key] || (spatial[key] = [])).push(id);\n"
)
NODE_EDGE_LOOKUP = "      const a = nodes[source.from], b = nodes[source.to];\n"
EDGE_INDEX_START = "      const minLon = Math.min(a.lon, b.lon), maxLon = Math.max(a.lon, b.lon);\n"
EDGE_INDEX_END = "      if (consumeGraphInput) raw.edges[sourceIndex] = null;"
NEAREST_SPATIAL = "    const size = graph.spatialCellSize || 0.005, spatial = graph.spatial;\n"
NEAREST_SEGMENT_CHECK = (
    "    if (!graph?.segments || !Number.isFinite(lon) || !Number.isFinite(lat) || Math.abs(lon) > 180 || Math.abs(lat) > 90 ||\n"
)
NEAREST_SEGMENT_LOOKUP = "      for (const s of graph.segments[(cx + dx) + \":\" + (cy + dy)] || []) candidates.add(s);\n"

BUILDERS = '''  function buildNodeSpatialIndex(graph) {
    if (graph.spatial && Object.keys(graph.spatial).length) return graph.spatial;
    const spatial = Object.create(null), size = graph.spatialCellSize || 0.005;
    for (const id in graph.nodes) {
      const point = graph.nodes[id];
      if (!point) continue;
      const key = cellKey(point.lon, point.lat, size);
      (spatial[key] || (spatial[key] = [])).push(id);
    }
    graph.spatial = spatial;
    return spatial;
  }

  function buildSegmentIndex(graph) {
    if (graph.segments && Object.keys(graph.segments).length) return graph.segments;
    const segments = Object.create(null), size = graph.segmentCellSize || 0.005;
    const nodes = graph.nodes, adjacency = graph.adjacency;
    for (const from in adjacency) {
      const a = nodes[from];
      if (!a) continue;
      for (const edge of adjacency[from]) {
        const b = nodes[edge.to];
        if (!b) continue;
        const minLon = Math.min(a.lon, b.lon), maxLon = Math.max(a.lon, b.lon);
        const minLat = Math.min(a.lat, b.lat), maxLat = Math.max(a.lat, b.lat);
        const segment = { from, to: edge.to, edge, minLon, maxLon, minLat, maxLat };
        const x0 = Math.floor(minLon / size), x1 = Math.floor(maxLon / size);
        const y0 = Math.floor(minLat / size), y1 = Math.floor(maxLat / size);
        const area = (x1 - x0 + 1) * (y1 - y0 + 1);
        if (area <= 64) {
          for (let x = x0; x <= x1; x++) {
            for (let y = y0; y <= y1; y++) {
              const key = x + ":" + y;
              (segments[key] || (segments[key] = [])).push(segment);
            }
          }
        } else {
          const seenCells = new Set();
          const addCell = (x, y) => {
            const key = x + ":" + y;
            if (seenCells.has(key)) return;
            seenCells.add(key);
            (segments[key] || (segments[key] = [])).push(segment);
          };
          const steps = Math.max(2, Math.ceil(Math.max(maxLon - minLon, maxLat - minLat) / (size * 0.5)));
          for (let i = 0; i <= steps; i++) {
            const t = i / steps, lon = a.lon + (b.lon - a.lon) * t, lat = a.lat + (b.lat - a.lat) * t;
            const x = Math.floor(lon / size), y = Math.floor(lat / size);
            for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) addCell(x + dx, y + dy);
          }
        }
      }
    }
    graph.segments = segments;
    return segments;
  }

'''


def patch_graph(source: str) -> str:
    marker = "  function buildSegmentIndex(graph) {"
    if marker in source:
        required = (
            "  function buildNodeSpatialIndex(graph) {",
            "if (graph.spatial && Object.keys(graph.spatial).length) return graph.spatial;",
            "if (graph.segments && Object.keys(graph.segments).length) return graph.segments;",
            "const spatial = graph.spatial || buildNodeSpatialIndex(graph);",
            "const segments = graph.segments || buildSegmentIndex(graph);",
            "for (const s of segments[(cx + dx) + \":\" + (cy + dy)] || []) candidates.add(s);",
            "spatial = null, segments = null",
        )
        missing = [item for item in required if item not in source]
        graph_body = source.split("function toGraph", 1)[1].split("function buildNodeSpatialIndex", 1)[0]
        legacy_index_block_remains = (
            NODE_INDEX_BLOCK in graph_body or
            NODE_EDGE_LOOKUP in graph_body or
            EDGE_INDEX_START in graph_body
        )
        expected_sort = "found.sort((a, b) => a.score - b.score || Number(a.edge.edgeIndex ?? 0) - Number(b.edge.edgeIndex ?? 0));"
        if expected_sort not in source:
            missing.append(expected_sort)
        if missing or legacy_index_block_remains:
            raise ValueError("Lazy spatial-index patch is partial: " + ", ".join(missing))
        return source

    new_decl = (
        "const nodes = Object.create(null), adjacency = Object.create(null), "
        "spatial = null, segments = null, segmentSize = 0.005;"
    )
    if source.count(DECLARATION) != 1:
        raise ValueError("Expected exactly one known OSM graph declaration")
    if source.count(NODE_INDEX_BLOCK) != 1:
        raise ValueError("Expected exactly one eager node spatial-index block")
    if source.count(EDGE_INDEX_END) != 1:
        raise ValueError("Expected exactly one edge-consumption anchor")

    source = source.replace(DECLARATION, new_decl, 1)
    source = source.replace(NODE_INDEX_BLOCK, "", 1)
    if NODE_EDGE_LOOKUP in source:
        if source.count(NODE_EDGE_LOOKUP) != 1:
            raise ValueError("Expected exactly one edge endpoint lookup")
        if source.count(EDGE_INDEX_START) > 1:
            raise ValueError("Unexpected duplicate segment-bounds declarations")
        # Remove the full eager segment block. Reduced source fixtures may omit
        # the minLon/minLat declarations but still contain the segment object.
        start_anchor = EDGE_INDEX_START if EDGE_INDEX_START in source else "      const segment = "
        if source.count(start_anchor) != 1:
            raise ValueError("Expected exactly one eager segment-index construction")
        source = source.replace(NODE_EDGE_LOOKUP, "", 1)
        start = source.index(start_anchor)
        end = source.index(EDGE_INDEX_END, start)
        source = source[:start] + source[end:]
    else:
        # The source may already have compact edge records without a prebuilt
        # segment index. Preserve adjacency/edge conversion and add lazy indexing.
        if EDGE_INDEX_START in source:
            raise ValueError("Segment bounds exist without the expected endpoint lookup")
    nearest_spatial = (
        "    const size = graph.spatialCellSize || 0.005;\n"
        "    const spatial = graph.spatial && Object.keys(graph.spatial).length ? graph.spatial : (graph.spatial = buildNodeSpatialIndex(graph));\n"
    )
    if source.count(NEAREST_SPATIAL) != 1:
        raise ValueError("Expected exactly one nearest() spatial-index lookup")
    source = source.replace(NEAREST_SPATIAL, nearest_spatial, 1)

    # Accept the V1.6.2 source variant where segment indexes were never eagerly
    # built. The lazy builder below will supply the missing index on first query.
    source = source.replace(
        "    if (!graph?.segments || !Number.isFinite(lon)",
        "    if (!graph || !Number.isFinite(lon)",
        1,
    )
    if "function nearestSegments(graph" not in source or "if (!graph || !Number.isFinite(lon)" not in source:
        raise ValueError("Expected known nearestSegments() guard")
    anchor = "    limit = Math.min(100, Math.floor(limit));\n"
    if source.count(anchor) != 1:
        raise ValueError("Expected exactly one nearestSegments() limit clamp")
    source = source.replace(
        anchor,
        anchor + "    const segments = graph.segments && Object.keys(graph.segments).length ? graph.segments : (graph.segments = buildSegmentIndex(graph));\n",
        1,
    )
    if source.count(NEAREST_SEGMENT_LOOKUP) != 1:
        raise ValueError("Expected exactly one nearestSegments() cell lookup")
    source = source.replace(NEAREST_SEGMENT_LOOKUP,
        "      for (const s of segments[(cx + dx) + \":\" + (cy + dy)] || []) candidates.add(s);\n", 1)

    old_sort = "    found.sort((a, b) => a.score - b.score);"
    new_sort = "    found.sort((a, b) => a.score - b.score || Number(a.edge.edgeIndex ?? 0) - Number(b.edge.edgeIndex ?? 0));"
    if source.count(old_sort) != 1:
        raise ValueError("Expected exactly one nearestSegments() ranking block")
    source = source.replace(old_sort, new_sort, 1)

    builder_anchor = "  function distanceKm(a, b) {"
    if builder_anchor not in source:
        # The minimal graph fixture has local implementations and no shared helper.
        builder_anchor = "  function nearest(graph"
    if source.count(builder_anchor) != 1:
        raise ValueError("Expected exactly one lazy spatial-index builder insertion point")
    source = source.replace(builder_anchor, BUILDERS + builder_anchor, 1)

    return source


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    app_dir = parser.parse_args().app_dir.resolve()
    target = app_dir / "js" / "osm-graph.js"
    if not target.is_file():
        raise FileNotFoundError(f"OSM graph module not found: {target}")
    original = target.read_text(encoding="utf-8")
    patched = patch_graph(original)
    if patched != original:
        target.write_text(patched, encoding="utf-8", newline="\n")
        print("Node and segment spatial indexes now build lazily")
    else:
        print("Lazy spatial indexes already applied")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
