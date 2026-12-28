#!/usr/bin/env python3
"""Synthetic design prototype for partitioning a directed road graph into spatial tiles.

This is not a production route builder or a binary CSR writer. It validates node
ownership, single-copy directed edges, cross-tile portal references, long-edge
spatial indexes and via-node restriction ownership. Spatial coverage uses an exact supercover of the straight projected segment, including grid boundaries and corners.
"""
from __future__ import annotations
import argparse
import json
import math
from pathlib import Path
from typing import Any

MAX_MERCATOR_LAT = 85.0511287798066

def lonlat_to_tile(lon: float, lat: float, zoom: int) -> tuple[int, int]:
    if not isinstance(zoom, int) or zoom < 0 or zoom > 22:
        raise ValueError("zoom must be an integer in 0..22")
    if not math.isfinite(lon) or not math.isfinite(lat) or abs(lon) > 180 or abs(lat) > 90:
        raise ValueError("invalid lon/lat")
    n = 1 << zoom
    clipped = max(-MAX_MERCATOR_LAT, min(MAX_MERCATOR_LAT, lat))
    x = int(math.floor((lon + 180.0) / 360.0 * n))
    rad = math.radians(clipped)
    y_value = (1.0 - math.asinh(math.tan(rad)) / math.pi) / 2.0 * n
    y = int(math.floor(y_value))
    return max(0, min(n - 1, x)), max(0, min(n - 1, y))

def tile_id(lon: float, lat: float, zoom: int) -> str:
    x, y = lonlat_to_tile(lon, lat, zoom)
    return f"{zoom}/{x}/{y}"

def lonlat_to_world_tile(lon: float, lat: float, zoom: int) -> tuple[float, float]:
    """Project to continuous XYZ tile coordinates."""
    if not isinstance(zoom, int) or zoom < 0 or zoom > 22:
        raise ValueError("zoom must be an integer in 0..22")
    if not math.isfinite(lon) or not math.isfinite(lat) or abs(lon) > 180 or abs(lat) > 90:
        raise ValueError("invalid lon/lat")
    n = float(1 << zoom)
    clipped = max(-MAX_MERCATOR_LAT, min(MAX_MERCATOR_LAT, lat))
    x = (lon + 180.0) / 360.0 * n
    rad = math.radians(clipped)
    y = (1.0 - math.asinh(math.tan(rad)) / math.pi) / 2.0 * n
    return x, min(n, max(0.0, y))

def _near_integer(value: float, tolerance: float = 1e-10) -> int | None:
    nearest = round(value)
    return nearest if abs(value - nearest) <= tolerance else None

def _cells_touching_point(x: float, y: float, zoom: int) -> set[str]:
    """Return every closed XYZ grid cell touching a projected point."""
    n = 1 << zoom
    xi = _near_integer(x)
    yi = _near_integer(y)
    xs = [xi - 1, xi] if xi is not None else [math.floor(x)]
    ys = [yi - 1, yi] if yi is not None else [math.floor(y)]
    result = set()
    for raw_x in xs:
        for tile_y in ys:
            if 0 <= tile_y < n:
                result.add(f"{zoom}/{raw_x % n}/{tile_y}")
    return result

def _segment_supercover_tiles(
    a: list[float], b: list[float], zoom: int, max_cells: int = 1_000_000
) -> list[str]:
    """Enumerate all grid cells touched by a straight projected segment.

    The segment is straight in continuous WebMercator XYZ tile space, matching
    the usual projected polyline segment between two stored vertices. At exact
    grid boundaries/corners, all adjacent closed cells are included. X wraps at
    the antimeridian. If a segment would exceed max_cells, fail closed.
    """
    n = 1 << zoom
    x0, y0 = lonlat_to_world_tile(float(a[0]), float(a[1]), zoom)
    x1, y1 = lonlat_to_world_tile(float(b[0]), float(b[1]), zoom)

    # Take the shortest wrapped path across the world seam.
    dx = x1 - x0
    if dx > n / 2:
        x1 -= n
    elif dx < -n / 2:
        x1 += n
    dx = x1 - x0
    dy = y1 - y0

    if max_cells <= 0 or abs(dx) + abs(dy) > max_cells:
        raise ValueError("edge segment exceeds the spatial tile coverage limit")

    events = {0.0, 1.0}
    if dx != 0.0:
        low_x, high_x = sorted((x0, x1))
        first = math.floor(low_x) + 1
        last = math.ceil(high_x) - 1
        for grid_x in range(first, last + 1):
            t = (grid_x - x0) / dx
            if 0.0 < t < 1.0:
                events.add(t)
    if dy != 0.0:
        low_y, high_y = sorted((y0, y1))
        first = math.floor(low_y) + 1
        last = math.ceil(high_y) - 1
        for grid_y in range(first, last + 1):
            t = (grid_y - y0) / dy
            if 0.0 < t < 1.0:
                events.add(t)

    ordered = sorted(events)
    touched: set[str] = set()

    # Every crossing point is tested for all adjacent closed cells; this
    # captures corner-touch cells that a conventional Bresenham walk omits.
    for t in ordered:
        touched.update(_cells_touching_point(x0 + dx * t, y0 + dy * t, zoom))

    # One point from every open interval captures cells occupied between
    # crossings, including a segment that lies exactly along a grid boundary.
    for left, right in zip(ordered, ordered[1:]):
        if right - left <= 0.0:
            continue
        t = (left + right) / 2.0
        touched.update(_cells_touching_point(x0 + dx * t, y0 + dy * t, zoom))
        if len(touched) > max_cells:
            raise ValueError("edge segment exceeds the spatial tile coverage limit")

    if len(touched) > max_cells:
        raise ValueError("edge segment exceeds the spatial tile coverage limit")
    return sorted(touched, key=lambda key: tuple(int(part) for part in key.split("/")))

def sampled_shape_tiles(shape: list[list[float]], zoom: int) -> list[str]:
    if not isinstance(shape, list) or len(shape) < 2:
        raise ValueError("edge shape must contain at least two [lon, lat] points")
    if any(not isinstance(point, list) or len(point) != 2 for point in shape):
        raise ValueError("invalid edge shape point")
    result: set[str] = set()
    for point in shape:
        lonlat_to_world_tile(float(point[0]), float(point[1]), zoom)
    for a, b in zip(shape, shape[1:]):
        result.update(_segment_supercover_tiles(a, b, zoom))
        if len(result) > 1_000_000:
            raise ValueError("edge shape exceeds the spatial tile coverage limit")
    return sorted(result, key=lambda key: tuple(int(part) for part in key.split("/")))

def build_partition(raw: dict[str, Any], zoom: int = 12) -> dict[str, Any]:
    if not isinstance(raw, dict) or not isinstance(raw.get("nodes"), list) or not isinstance(raw.get("edges"), list):
        raise ValueError("input must have nodes[] and edges[]")
    node_records = raw["nodes"]
    edge_records = raw["edges"]
    node_by_id: dict[str, dict[str, Any]] = {}
    for node in node_records:
        if not isinstance(node, dict) or "id" not in node:
            raise ValueError("node requires id/lon/lat")
        node_id = str(node["id"])
        if node_id in node_by_id:
            raise ValueError("duplicate node id: " + node_id)
        lon, lat = float(node["lon"]), float(node["lat"])
        lonlat_to_tile(lon, lat, zoom)
        node_by_id[node_id] = {"id": node_id, "lon": lon, "lat": lat}

    # Stable dense IDs for this source snapshot. A real builder would persist a
    # deterministic region dictionary and keep OSM IDs out of the mobile heap.
    ordered_ids = sorted(node_by_id, key=lambda value: (0, int(value)) if value.isdigit() else (1, value))
    dense = {node_id: index for index, node_id in enumerate(ordered_ids)}
    way_ids = sorted({str(edge.get("wayId") or "") for edge in edge_records})
    way_index = {way_id: index for index, way_id in enumerate(way_ids)}

    node_owner: dict[int, str] = {}
    tiles: dict[str, dict[str, Any]] = {}
    for node_id in ordered_ids:
        node = node_by_id[node_id]
        did = dense[node_id]
        tid = tile_id(node["lon"], node["lat"], zoom)
        node_owner[did] = tid
        tile = tiles.setdefault(tid, {"id": tid, "nodes": [], "edges": [], "portals": [], "turnRestrictions": []})
        tile["nodes"].append({
            "nodeId": did,
            "lonE7": round(node["lon"] * 1e7),
            "latE7": round(node["lat"] * 1e7)
        })

    portal_index = []
    spatial_edge_index: dict[str, list[int]] = {}
    edge_ledger = []
    for edge_id, edge in enumerate(edge_records):
        if not isinstance(edge, dict):
            raise ValueError("edge must be an object")
        source_id, target_id = str(edge.get("from")), str(edge.get("to"))
        if source_id not in dense or target_id not in dense:
            raise ValueError(f"edge endpoint missing at edge index {edge_id}")
        source, target = dense[source_id], dense[target_id]
        source_tile, target_tile = node_owner[source], node_owner[target]
        way = str(edge.get("wayId") or "")
        shape = edge.get("shape") or [
            [node_by_id[source_id]["lon"], node_by_id[source_id]["lat"]],
            [node_by_id[target_id]["lon"], node_by_id[target_id]["lat"]]
        ]
        spatial_tiles = sampled_shape_tiles(shape, zoom)

        stored = {
            "edgeId": edge_id,
            "fromNode": source,
            "toNode": target,
            "wayIndex": way_index[way],
            "lengthM": float(edge.get("lengthM", 0.0)),
            "speedKmh": float(edge.get("speedKmh", 0.0)),
            "flags": int(edge.get("flags", 0)),
            "sourceTile": source_tile,
            "targetTile": target_tile
        }
        tiles[source_tile]["edges"].append(stored)
        if source_tile != target_tile:
            portal = {
                "edgeId": edge_id,
                "fromNode": source,
                "toNode": target,
                "fromTile": source_tile,
                "toTile": target_tile,
                "targetLonE7": round(node_by_id[target_id]["lon"] * 1e7),
                "targetLatE7": round(node_by_id[target_id]["lat"] * 1e7)
            }
            portal_index.append(portal)
            tiles[source_tile]["portals"].append(portal)
        for spatial_tile in spatial_tiles:
            spatial_edge_index.setdefault(spatial_tile, []).append(edge_id)
        edge_ledger.append({
            "edgeId": edge_id,
            "fromNode": source,
            "toNode": target,
            "sourceTile": source_tile,
            "targetTile": target_tile,
            "spatialTiles": spatial_tiles
        })

    restrictions = raw.get("turnRestrictions", [])
    if not isinstance(restrictions, list):
        raise ValueError("turnRestrictions must be an array")
    for row_id, restriction in enumerate(restrictions):
        via_id = str(restriction.get("viaNode"))
        from_way = str(restriction.get("fromWay"))
        to_way = str(restriction.get("toWay"))
        kind = restriction.get("kind")
        if via_id not in dense:
            raise ValueError(f"turn restriction via node missing at row {row_id}")
        if from_way not in way_index or to_way not in way_index:
            raise ValueError(f"turn restriction way missing at row {row_id}")
        if kind not in ("no", "only"):
            raise ValueError(f"unsupported turn restriction kind at row {row_id}")
        via_dense = dense[via_id]
        owner = node_owner[via_dense]
        tiles[owner]["turnRestrictions"].append({
            "viaNode": via_dense,
            "fromWayIndex": way_index[from_way],
            "toWayIndex": way_index[to_way],
            "kind": kind,
            "restriction": str(restriction.get("restriction") or "")
        })

    for tile in tiles.values():
        tile["nodes"].sort(key=lambda item: item["nodeId"])
        tile["edges"].sort(key=lambda item: item["edgeId"])
        tile["portals"].sort(key=lambda item: item["edgeId"])
        tile["turnRestrictions"].sort(key=lambda item: (item["viaNode"], item["fromWayIndex"], item["toWayIndex"], item["kind"]))
    for key in spatial_edge_index:
        spatial_edge_index[key] = sorted(set(spatial_edge_index[key]))

    output = {
        "graphTileSchemaVersion": 1,
        "region": str(raw.get("region") or "fixture"),
        "tileZoom": zoom,
        "tileCount": len(tiles),
        "nodeCount": len(node_by_id),
        "directedEdgeCount": len(edge_records),
        "portalCount": len(portal_index),
        "turnRestrictionCount": len(restrictions),
        "wayDictionary": way_ids,
        "tiles": {key: tiles[key] for key in sorted(tiles)},
        "portalIndex": sorted(portal_index, key=lambda item: (item["fromTile"], item["edgeId"])),
        "spatialEdgeIndex": {key: spatial_edge_index[key] for key in sorted(spatial_edge_index)},
        "edgeLedger": edge_ledger
    }
    validate_partition(output, raw)
    return output

def validate_partition(output: dict[str, Any], raw: dict[str, Any]) -> None:
    nodes = [item["nodeId"] for tile in output["tiles"].values() for item in tile["nodes"]]
    if sorted(nodes) != list(range(output["nodeCount"])) or len(nodes) != len(set(nodes)):
        raise ValueError("node ownership is not unique/complete")
    edges = [item["edgeId"] for tile in output["tiles"].values() for item in tile["edges"]]
    if sorted(edges) != list(range(output["directedEdgeCount"])) or len(edges) != len(set(edges)):
        raise ValueError("directed edge ledger is not unique/complete")
    expected_portals = sum(1 for item in output["edgeLedger"] if item["sourceTile"] != item["targetTile"])
    if expected_portals != output["portalCount"]:
        raise ValueError("cross-tile portal count mismatch")
    for portal in output["portalIndex"]:
        if portal["edgeId"] not in edges:
            raise ValueError("portal references an edge that is not stored")
        if portal["fromTile"] == portal["toTile"]:
            raise ValueError("same-tile edge should not create a portal")
    restriction_rows = sum(len(tile["turnRestrictions"]) for tile in output["tiles"].values())
    if restriction_rows != len(raw.get("turnRestrictions", [])):
        raise ValueError("turn restriction rows were dropped or duplicated")
    ledger_by_id = {row["edgeId"]: row for row in output["edgeLedger"]}
    expected_spatial: dict[str, list[int]] = {}
    for row in output["edgeLedger"]:
        for tile_id_value in row["spatialTiles"]:
            expected_spatial.setdefault(tile_id_value, []).append(row["edgeId"])
    expected_spatial = {key: sorted(set(value)) for key, value in expected_spatial.items()}
    if output["spatialEdgeIndex"] != expected_spatial:
        raise ValueError("spatial edge index is incomplete or contains unknown references")
    expected_portal_ids = {
        row["edgeId"] for row in output["edgeLedger"]
        if row["sourceTile"] != row["targetTile"]
    }
    actual_portal_ids = [portal["edgeId"] for portal in output["portalIndex"]]
    if len(actual_portal_ids) != len(set(actual_portal_ids)) or set(actual_portal_ids) != expected_portal_ids:
        raise ValueError("portal index is incomplete, duplicated or contains unknown references")
    for portal in output["portalIndex"]:
        row = ledger_by_id.get(portal["edgeId"])
        if not row or portal["fromTile"] != row["sourceTile"] or portal["toTile"] != row["targetTile"]:
            raise ValueError("portal endpoint does not match its directed edge")
        if portal["fromNode"] != row["fromNode"] or portal["toNode"] != row["toNode"]:
            raise ValueError("portal node references do not match its directed edge")

def partition_file(input_path: Path, output_dir: Path, zoom: int) -> dict[str, Any]:
    raw = json.loads(input_path.read_text(encoding="utf-8"))
    output = build_partition(raw, zoom)
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest = {key: value for key, value in output.items() if key not in ("tiles", "edgeLedger")}
    manifest["tiles"] = []
    for tile_id_value, tile in output["tiles"].items():
        payload = json.dumps(tile, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        file_name = tile_id_value.replace("/", "_") + ".json"
        path = output_dir / file_name
        path.write_bytes(payload)
        manifest["tiles"].append({
            "tileId": tile_id_value,
            "file": file_name,
            "bytes": len(payload),
            "nodeCount": len(tile["nodes"]),
            "directedEdgeCount": len(tile["edges"]),
            "portalCount": len(tile["portals"]),
            "turnRestrictionCount": len(tile["turnRestrictions"])
        })
    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--zoom", default=12, type=int)
    args = parser.parse_args()
    result = partition_file(args.input, args.output_dir, args.zoom)
    print(json.dumps({
        "graphTileSchemaVersion": result["graphTileSchemaVersion"],
        "tileZoom": result["tileZoom"],
        "tileCount": result["tileCount"],
        "nodeCount": result["nodeCount"],
        "directedEdgeCount": result["directedEdgeCount"],
        "portalCount": result["portalCount"],
        "turnRestrictionCount": result["turnRestrictionCount"]
    }, sort_keys=True))

if __name__ == "__main__":
    main()
