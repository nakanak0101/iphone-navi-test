#!/usr/bin/env python3
from __future__ import annotations

import argparse
import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apply_facility_adjacency_audit_patch import patch_build_region  # noqa: E402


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
        "facility_adjacency_audit_builder", app_dir / "tools" / "build_region.py"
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
    assert updated == source, "facility-adjacency patch must be idempotent"
    compile(source, str(builder_path), "exec")

    module = load_builder(args.app_dir)
    collector = module.Collector(PolygonStub())
    collector.ways = [
        ("500", {"highway":"services","name":"Test SA","area":"yes"},
         [("1",139.80,35.60),("2",139.81,35.60),("3",139.81,35.61),("1",139.80,35.60)]),
        ("501", {"highway":"rest_area","name":"Test PA"},
         [("4",139.82,35.60),("5",139.83,35.60),("6",139.83,35.61),("4",139.82,35.60)]),
        # A motorway_link shares one interior way node with the services outline.
        ("510", {"highway":"motorway_link","oneway":"yes","name":"Access ramp"},
         [("7",139.79,35.60),("1",139.80,35.60),("8",139.82,35.60)]),
        # Internal service road shares an endpoint node and has purpose-limited access.
        ("511", {"highway":"service","service":"parking_aisle","access":"customers"},
         [("3",139.81,35.61),("9",139.82,35.61)]),
        # Rest-area candidate road has purpose-limited but currently accepted access.
        ("512", {"highway":"service","access":"customers","oneway":"-1"},
         [("5",139.83,35.60),("10",139.84,35.60)]),
        ("520", {"highway":"residential"},
         [("20",139.85,35.60),("21",139.86,35.60)]),
        ("502", {"highway":"services","name":"Sample Cap SA","area":"yes"},
         [("300",139.80,35.70),("301",139.81,35.70),("302",139.81,35.71),("300",139.80,35.70)]),
    ]
    for idx in range(51):
        collector.ways.append((
            str(600+idx),
            {"highway":"service","service":"parking_aisle"},
            [("300",139.80,35.70),(str(1000+idx),139.80+idx*0.0001,35.72)],
        ))

    report = collector._regional_facility_adjacency_audit_report()
    assert report["scope"] == "regional_bbox_retained_ways_only"
    assert report["featureWaysByHighway"] == {"rest_area":1,"services":2}
    assert report["facilitySampleCount"] == 3

    by_id = {row["facilityWayId"]: row for row in report["facilities"]}
    sa = by_id["500"]
    assert sa["closedWay"] is True
    assert sa["sharedNodeRoadWayCount"] == 2
    sa_roads = {row["roadWayId"]: row for row in sa["sampledRoadWays"]}
    assert set(sa_roads) == {"510","511"}
    assert sa_roads["510"]["highway"] == "motorway_link"
    assert sa_roads["510"]["onewayDirection"] == "forward"
    assert sa_roads["510"]["sharedAtRoadEndpoint"] is False  # node 1 is interior in the access-ramp geometry.
    assert sa_roads["511"]["selectedAccess"]["value"] == "customers"
    assert "entrance" not in sa_roads["511"]

    pa = by_id["501"]
    assert pa["sharedNodeRoadWayCount"] == 1
    pa_road = pa["sampledRoadWays"][0]
    assert pa_road["roadWayId"] == "512"
    assert pa_road["onewayDirection"] == "reverse"
    assert pa_road["selectedAccess"]["value"] == "customers"
    assert "not proof of a drivable entrance" in report["interpretation"]

    # The diagnostic only sees ways retained by Collector.way(). A private
    # service road must be rejected before entering the retained-way list.
    private_collector = module.Collector(PolygonStub())
    private_collector.way(Way(
        "513",
        {"highway":"service","access":"private","oneway":"-1"},
        [("11",139.84,35.60),("12",139.85,35.60)],
    ))
    assert private_collector.ways == []
    assert private_collector.highway_class_accounting["rejectedByAccess"]["service"] == 1

    sample_cap = by_id["502"]
    assert sample_cap["sharedNodeRoadWayCount"] == 51
    assert len(sample_cap["sampledRoadWays"]) == 50
    assert sample_cap["truncatedRoadWaySamples"] == 1


if __name__ == "__main__":
    main()
