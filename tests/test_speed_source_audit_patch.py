#!/usr/bin/env python3
from __future__ import annotations

import argparse
import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apply_speed_source_audit_patch import patch_build_region  # noqa: E402


class Location:
    def __init__(self, lon, lat, valid=True):
        self.lon = lon
        self.lat = lat
        self._valid = valid

    def valid(self):
        return self._valid


class WayNode:
    def __init__(self, ref, lon, lat, valid=True):
        self.ref = ref
        self.location = Location(lon, lat, valid)


class Way:
    def __init__(self, way_id, tags, nodes):
        self.id = way_id
        self.tags = list(tags.items())
        self.nodes = [WayNode(*node) for node in nodes]


class PolygonStub:
    bounds = (0.0, 0.0, 1.0, 1.0)

    def covers(self, point):
        return True


def load_builder(app_dir: Path):
    fake_osmium = types.ModuleType("osmium")

    class SimpleHandler:
        def __init__(self):
            pass

    fake_osmium.SimpleHandler = SimpleHandler
    geometry = types.ModuleType("shapely.geometry")
    geometry.shape = lambda value: value
    geometry.Point = lambda lon, lat: (lon, lat)
    geometry.Polygon = lambda coordinates: coordinates
    ops = types.ModuleType("shapely.ops")
    ops.transform = lambda fn, value: value
    shapely = types.ModuleType("shapely")
    shapely.geometry = geometry
    shapely.ops = ops
    sys.modules["osmium"] = fake_osmium
    sys.modules["shapely"] = shapely
    sys.modules["shapely.geometry"] = geometry
    sys.modules["shapely.ops"] = ops
    sys.path.insert(0, str(app_dir / "tools"))
    spec = importlib.util.spec_from_file_location(
        "speed_source_audit_builder", app_dir / "tools" / "build_region.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", required=True, type=Path)
    args = parser.parse_args()
    builder_path = args.app_dir / "tools" / "build_region.py"
    source = builder_path.read_text(encoding="utf-8")
    updated = patch_build_region(source)
    assert updated == source, "speed-source patch must be idempotent"
    compile(source, str(builder_path), "exec")

    module = load_builder(args.app_dir)
    collector = module.Collector(PolygonStub())
    cases = [
        (1, {"highway":"motorway","oneway":"no","maxspeed:forward":"100 mph","maxspeed":"80"}),
        (2, {"highway":"residential","maxspeed":"30 mph"}),
        (3, {"highway":"service"}),
        (4, {"highway":"raceway"}),
        # A non-numeric directional value shadows the generic value in that direction.
        (5, {"highway":"motorway","oneway":"no","maxspeed:forward":"signals","maxspeed":"50"}),
    ]
    for way_id, tags in cases:
        coords = [(str(way_id)+"a", 139.80, 35.60), (str(way_id)+"b", 139.81, 35.60)]
        _, edges = module.compile_way_segments(str(way_id), tags, coords, lambda lon, lat: True)
        assert len(edges) == 2
        collector.record_compiled_way(tags, edges)

    # Reverse one-way roads use the backward-specific speed and reverse geometry.
    reverse_tags = {
        "highway":"primary",
        "oneway":"-1",
        "maxspeed:backward":"45",
        "maxspeed":"60",
    }
    reverse_coords = [("6a",139.80,35.60),("6b",139.81,35.60)]
    _, reverse_edges = module.compile_way_segments(
        "6", reverse_tags, reverse_coords, lambda lon, lat: True
    )
    assert len(reverse_edges) == 1
    assert reverse_edges[0]["from"] == "6b" and reverse_edges[0]["to"] == "6a"
    assert reverse_edges[0]["speed"] == 45
    collector.record_compiled_way(reverse_tags, reverse_edges)

    report = collector._compiled_speed_source_report()
    assert report["motorway"]["directedEdges"] == 4
    assert report["motorway"]["edgeCountBySource"] == {
        "direction_specific_maxspeed": 1,
        "generic_maxspeed": 2,
        "highway_class_default": 1,
    }
    assert report["residential"]["edgeCountBySource"] == {"generic_maxspeed": 2}
    assert report["service"]["edgeCountBySource"] == {"highway_class_default": 2}
    assert report["raceway"]["edgeCountBySource"] == {"final_25_kmh_fallback": 2}
    assert report["primary"]["edgeCountBySource"] == {"direction_specific_maxspeed": 1}
    assert report["primary"]["edgeCountBySpeedKmh"] == {"45": 1}
    assert report["motorway"]["edgeCountBySpeedKmh"]["160.934"] == 1
    assert report["motorway"]["edgeCountBySpeedKmh"]["80"] == 1
    assert report["motorway"]["edgeCountBySpeedKmh"]["90"] == 1
    assert report["motorway"]["edgeCountBySpeedKmh"]["50"] == 1
    assert report["residential"]["edgeCountBySpeedKmh"]["48.2802"] == 2
    assert report["service"]["edgeCountBySpeedKmh"]["15"] == 2
    assert report["raceway"]["edgeCountBySpeedKmh"]["25"] == 2

    # Deliberately corrupted edge speed must fail closed instead of polluting counts.
    bad_tags = {"highway":"primary","oneway":"yes","maxspeed":"60"}
    _, bad_edges = module.compile_way_segments(
        "bad", bad_tags, reverse_coords, lambda lon, lat: True
    )
    bad_edges[0]["speed"] += 1
    try:
        module.Collector(PolygonStub()).record_compiled_way(bad_tags, bad_edges)
    except RuntimeError as exc:
        assert "disagrees with compile_way_segments" in str(exc)
    else:
        raise AssertionError("speed audit must reject an edge with a mismatched speed")

    # Every reported histogram reconciles to the actual compiled edge count.
    for row in report.values():
        assert sum(row["edgeCountBySource"].values()) == row["directedEdges"]
        assert sum(row["edgeCountBySpeedKmh"].values()) == row["directedEdges"]

    print("PASS: reverse one-way attribution and fail-closed edge-speed verification")


if __name__ == "__main__":
    main()
