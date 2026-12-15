#!/usr/bin/env python3
"""Add an opt-in consuming graph conversion path to reduce transient heap use."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys


def patch_osm_graph(source: str) -> str:
    marker = "const consumeGraphInput = options?.consume === true;"
    if marker in source:
        required = (
            "for (const id in raw.nodes)",
            "if (consumeGraphInput) raw.nodes = null;",
            "for (let sourceIndex = 0; sourceIndex < raw.edges.length; sourceIndex++)",
            "if (consumeGraphInput) raw.edges[sourceIndex] = null;",
            "if (consumeGraphInput) raw.edges = null;",
            "sourceTurnRestrictions",
            "sourceEdgeCount",
            "for (const id in adjacency)",
            "if (speed > maxSpeedKmh) maxSpeedKmh = speed;",
            "const area = (x1 - x0 + 1) * (y1 - y0 + 1);",
            "const seenCells = new Set();",
            "const addCell = (x, y) => {",
            "if (seenCells.has(key)) return;",
            "addCell(x + dx, y + dy);",
        )
        missing = [item for item in required if item not in source]
        if "const cells = [];" in source or "for (const key of new Set(cells))" in source:
            missing.append("remove per-edge temporary cells array")
        if "Object.values(adjacency)" in source:
            missing.append("avoid Object.values(adjacency) temporary allocation")
        required = (
            "graph._spatialReady === true",
            "graph._segmentsReady === true",
            "if (graph._spatialReady === true) return graph.spatial;",
            "if (graph._segmentsReady === true) return graph.segments;",
        )
        missing.extend(item for item in required if item not in source)
        if "Object.keys(graph.spatial).length" in source or "Object.keys(graph.segments).length" in source:
            missing.append("remove repeated Object.keys spatial-index checks")
        if missing:
            raise ValueError("Graph conversion patch is incomplete: " + ", ".join(missing))
        return source

    replacements = [
        (
            "  function toGraph(raw) {\n"
            "    if (!raw || raw.schemaVersion < 2 || !raw.nodes || !Array.isArray(raw.edges)) throw new Error(\"道路データ形式が不正です\");\n"
            "    const nodes = Object.create(null), adjacency = Object.create(null), spatial = Object.create(null), segments = Object.create(null), segmentSize = 0.005;",
            "  function toGraph(raw, options = {}) {\n"
            "    if (!raw || raw.schemaVersion < 2 || !raw.nodes || !Array.isArray(raw.edges)) throw new Error(\"道路データ形式が不正です\");\n"
            "    const consumeGraphInput = options?.consume === true;\n"
            "    const sourceTurnRestrictions = raw.turnRestrictions;\n"
            "    const metadata = raw.metadata || {};\n"
            "    const region = raw.region;\n"
            "    const sourceEdgeCount = raw.edges.length;\n"
            "    const nodes = Object.create(null), adjacency = Object.create(null), spatial = Object.create(null), segments = Object.create(null), segmentSize = 0.005;"
        ),
        (
            "    for (const [id, p] of Object.entries(raw.nodes)) {",
            "    for (const id in raw.nodes) {\n"
            "      if (!Object.prototype.hasOwnProperty.call(raw.nodes, id)) continue;\n"
            "      const p = raw.nodes[id];"
        ),
        (
            "    let edgeIndex = 0;\n"
            "    for (const source of raw.edges) {",
            "    if (consumeGraphInput) raw.nodes = null;\n"
            "    let edgeIndex = 0;\n"
            "    for (let sourceIndex = 0; sourceIndex < raw.edges.length; sourceIndex++) {\n"
            "      const source = raw.edges[sourceIndex];"
        ),
        (
            "      // Very long segments are indexed by their midpoint as well as endpoints to limit memory.\n"
            "      const cells = [];\n"
            "      if ((x1 - x0 + 1) * (y1 - y0 + 1) <= 64) {\n"
            "        for (let x = x0; x <= x1; x++) for (let y = y0; y <= y1; y++) cells.push(x + \":\" + y);\n"
            "      } else {\n"
            "        // Sample long segments at half-cell intervals so a query near the middle\n"
            "        // cannot miss a road whose endpoints happen to be far away.\n"
            "        const steps = Math.max(2, Math.ceil(Math.max(maxLon - minLon, maxLat - minLat) / (segmentSize * 0.5)));\n"
            "        for (let i = 0; i <= steps; i++) {\n"
            "          const t = i / steps, lon = a.lon + (b.lon - a.lon) * t, lat = a.lat + (b.lat - a.lat) * t;\n"
            "          const x = Math.floor(lon / segmentSize), y = Math.floor(lat / segmentSize);\n"
            "          for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) cells.push((x + dx) + \":\" + (y + dy));\n"
            "        }\n"
            "      }\n"
            "      for (const key of new Set(cells)) (segments[key] || (segments[key] = [])).push(segment);",
            "      const area = (x1 - x0 + 1) * (y1 - y0 + 1);\n"
            "      if (area <= 64) {\n"
            "        // Short segments occupy a unique rectangular cell grid; add directly without an intermediate array or Set.\n"
            "        for (let x = x0; x <= x1; x++) {\n"
            "          for (let y = y0; y <= y1; y++) {\n"
            "            const key = x + \":\" + y;\n"
            "            (segments[key] || (segments[key] = [])).push(segment);\n"
            "          }\n"
            "        }\n"
            "      } else {\n"
            "        // Long segments are sampled. Neighboring samples overlap, so deduplicate as each cell is indexed.\n"
            "        const seenCells = new Set();\n"
            "        const addCell = (x, y) => {\n"
            "          const key = x + \":\" + y;\n"
            "          if (seenCells.has(key)) return;\n"
            "          seenCells.add(key);\n"
            "          (segments[key] || (segments[key] = [])).push(segment);\n"
            "        };\n"
            "        const steps = Math.max(2, Math.ceil(Math.max(maxLon - minLon, maxLat - minLat) / (segmentSize * 0.5)));\n"
            "        for (let i = 0; i <= steps; i++) {\n"
            "          const t = i / steps, lon = a.lon + (b.lon - a.lon) * t, lat = a.lat + (b.lat - a.lat) * t;\n"
            "          const x = Math.floor(lon / segmentSize), y = Math.floor(lat / segmentSize);\n"
            "          for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) addCell(x + dx, y + dy);\n"
            "        }\n"
            "      }\n"
            "      if (consumeGraphInput) raw.edges[sourceIndex] = null;"
        ),
        (
            "    }\n"
            "    const maxSpeedKmh = Object.values(adjacency).reduce((max, list) => list.reduce((m, edge) => Math.max(m, edge.speed || 25), max), 0);",
            "    }\n"
            "    if (consumeGraphInput) raw.edges = null;\n"
            "    let maxSpeedKmh = 0;\n"
            "    for (const id in adjacency) {\n"
            "      if (!Object.prototype.hasOwnProperty.call(adjacency, id)) continue;\n"
            "      const list = adjacency[id];\n"
            "      for (let i = 0; i < list.length; i++) {\n"
            "        const speed = list[i].speed || 25;\n"
            "        if (speed > maxSpeedKmh) maxSpeedKmh = speed;\n"
            "      }\n"
            "    }"
        ),
        (
            "    if (!edgeIndex && raw.edges.length) throw new Error(\"有効な道路エッジがありません\");",
            "    if (!edgeIndex && sourceEdgeCount) throw new Error(\"有効な道路エッジがありません\");"
        ),
        (
            "      turnRestrictions: Array.isArray(raw.turnRestrictions) ? raw.turnRestrictions.filter(r => r && r.viaNode != null && r.fromWay != null && r.toWay != null && [\"no\", \"only\"].includes(r.kind)) : [],\n"
            "      metadata: raw.metadata || {}, region: raw.region };",
            "      turnRestrictions: Array.isArray(sourceTurnRestrictions) ? sourceTurnRestrictions.filter(r => r && r.viaNode != null && r.fromWay != null && r.toWay != null && [\"no\", \"only\"].includes(r.kind)) : [],\n"
            "      metadata, region, _spatialReady: false, _segmentsReady: false };"
        ),
    ]
    patched = source
    for block_index, (old, new) in enumerate(replacements, start=1):
        matches = patched.count(old)
        if matches != 1:
            preview = old[:120].replace("\\n", "\\\\n")
            raise ValueError(
                f"Graph conversion source block #{block_index} expected once, found {matches}: {preview}"
            )
        patched = patched.replace(old, new, 1)

    index_replacements = [
        (
            "    if (graph.spatial && Object.keys(graph.spatial).length) return graph.spatial;",
            "    if (graph._spatialReady === true) return graph.spatial;"
        ),
        (
            "    graph.spatial = spatial;\\n    return spatial;",
            "    graph.spatial = spatial;\\n    graph._spatialReady = true;\\n    return spatial;"
        ),
        (
            "    if (graph.segments && Object.keys(graph.segments).length) return graph.segments;",
            "    if (graph._segmentsReady === true) return graph.segments;"
        ),
        (
            "    graph.segments = segments;\\n    return segments;\\n  }",
            "    graph.segments = segments;\\n    graph._segmentsReady = true;\\n    return segments;\\n  }"
        ),
        (
            "const spatial = graph.spatial && Object.keys(graph.spatial).length ? graph.spatial : (graph.spatial = buildNodeSpatialIndex(graph));",
            "const spatial = graph._spatialReady === true ? graph.spatial : buildNodeSpatialIndex(graph);"
        ),
        (
            "const segments = graph.segments && Object.keys(graph.segments).length ? graph.segments : (graph.segments = buildSegmentIndex(graph));",
            "const segments = graph._segmentsReady === true ? graph.segments : buildSegmentIndex(graph);"
        ),
    ]
    for old, new in index_replacements:
        if old not in patched:
            if new in patched:
                continue
            raise ValueError("Missing spatial-index readiness anchor: " + old[:100])
        if patched.count(old) != 1:
            raise ValueError("Ambiguous spatial-index readiness anchor: " + old[:100])
        patched = patched.replace(old, new, 1)

    if "Object.keys(graph.spatial).length" in patched or "Object.keys(graph.segments).length" in patched:
        raise ValueError("Per-call Object.keys index checks remain")
    return patched


def patch_navigation(source: str) -> str:
    # Avoid copying the full node and adjacency dictionaries for every route request.
    old_nodes = "    const nodes = { ...graph.nodes }, adjacency = { ...graph.adjacency };"
    new_nodes = (
        "    // Prototype overlays keep the regional graph shared; only virtual endpoints are own properties.\\n"
        "    const nodes = Object.create(graph.nodes);\\n"
        "    const adjacency = Object.create(graph.adjacency);"
    )
    old_overlay = "    const overlay = { ...graph, nodes, adjacency };"
    new_overlay = (
        "    const overlay = Object.create(graph);\\n"
        "    overlay.nodes = nodes;\\n"
        "    overlay.adjacency = adjacency;"
    )
    if new_nodes in source and new_overlay in source:
        return source
    if source.count(old_nodes) != 1 or source.count(old_overlay) != 1:
        raise ValueError("Expected exact legacy navigation overlay anchors")
    return source.replace(old_nodes, new_nodes, 1).replace(old_overlay, new_overlay, 1)


def patch_app(source: str) -> str:
    marker = "NaviOSMGraph.toGraph(raw,{consume:true})"
    if marker in source:
        required = (
            "let raw=JSON.parse(await decodePackageJSON(blob));",
            "raw=null;",
            "Number(graph.metadata?.restrictionRelationsFound||0)",
        )
        missing = [item for item in required if item not in source]
        if missing:
            raise ValueError("App memory patch is incomplete: " + ", ".join(missing))
        return source

    old = (
        "    const raw=JSON.parse(await decodePackageJSON(blob));\n"
        "    graph=NaviOSMGraph.toGraph(raw);"
    )
    new = (
        "    let raw=JSON.parse(await decodePackageJSON(blob));\n"
        "    graph=NaviOSMGraph.toGraph(raw,{consume:true});\n"
        "    raw=null;"
    )
    if source.count(old) != 1:
        raise ValueError("Expected exactly one known offline graph startup block")
    patched = source.replace(old, new, 1)

    old_meta = (
        "    const restrictions=Number(raw.metadata?.restrictionRelationsFound||0);\n"
        "    const compiled=Number(raw.metadata?.turnRestrictionsCompiled||raw.turnRestrictions?.length||0);\n"
        "    const unsupported=Number(raw.metadata?.turnRestrictionsUnsupported||0);\n"
        "    const outside=Number(raw.metadata?.turnRestrictionsOutsideGraph||0);"
    )
    new_meta = (
        "    const restrictions=Number(graph.metadata?.restrictionRelationsFound||0);\n"
        "    const compiled=Number(graph.metadata?.turnRestrictionsCompiled||graph.turnRestrictions?.length||0);\n"
        "    const unsupported=Number(graph.metadata?.turnRestrictionsUnsupported||0);\n"
        "    const outside=Number(graph.metadata?.turnRestrictionsOutsideGraph||0);"
    )
    if patched.count(old_meta) != 1:
        raise ValueError("Expected exactly one known routing metadata UI block")
    return patched.replace(old_meta, new_meta, 1)


def patch_app_dir(app_dir: Path) -> bool:
    graph_path = app_dir / "js" / "osm-graph.js"
    app_path = app_dir / "js" / "app.js"
    navigation_path = app_dir / "js" / "navigation.js"
    if not graph_path.is_file() or not app_path.is_file() or not navigation_path.is_file():
        raise FileNotFoundError("Expected js/osm-graph.js, js/app.js and js/navigation.js in the application tree")
    graph_old = graph_path.read_text(encoding="utf-8")
    app_old = app_path.read_text(encoding="utf-8")
    navigation_old = navigation_path.read_text(encoding="utf-8")
    graph_new = patch_osm_graph(graph_old)
    app_new = patch_app(app_old)
    navigation_new = patch_navigation(navigation_old)
    changed = graph_new != graph_old or app_new != app_old or navigation_new != navigation_old
    if graph_new != graph_old:
        graph_path.write_text(graph_new, encoding="utf-8", newline="\\n")
    if app_new != app_old:
        app_path.write_text(app_new, encoding="utf-8", newline="\\n")
    if navigation_new != navigation_old:
        navigation_path.write_text(navigation_new, encoding="utf-8", newline="\\n")
    return changed

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    args = parser.parse_args()
    changed = patch_app_dir(args.app_dir)
    print("Graph conversion memory patch " + ("applied" if changed else "already applied"))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
