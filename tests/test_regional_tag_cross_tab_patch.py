#!/usr/bin/env python3
from __future__ import annotations

import argparse
import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apply_regional_tag_cross_tab_patch import patch_build_region  # noqa: E402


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

    tools = app_dir / "tools"
    sys.path.insert(0, str(tools))
    path = tools / "build_region.py"
    spec = importlib.util.spec_from_file_location("regional_cross_tab_builder", path)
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
    assert updated == source, "regional cross-tab patch must be idempotent after application"
    compile(source, str(builder_path), "exec")

    module = load_builder(args.app_dir)
    collector = module.Collector(PolygonStub())
    cases = [
        Way(1, {"highway": "motorway", "surface": "asphalt", "motor_vehicle": "yes"},
            [(11, 0.10, 0.10), (12, 0.20, 0.10)]),
        Way(2, {"highway": "platform", "area": "yes"},
            [(21, 0.10, 0.20), (22, 0.20, 0.20), (23, 0.20, 0.30), (21, 0.10, 0.20)]),
        Way(3, {"highway": "footway", "surface": "paved"},
            [(31, 0.10, 0.30), (32, 0.20, 0.30)]),
        Way(4, {"highway": "primary", "access": "private", "area": "no"},
            [(41, 0.10, 0.40), (42, 0.20, 0.40)]),
        Way(5, {"highway": "primary", "oneway": "reversible"},
            [(51, 0.10, 0.50), (52, 0.20, 0.50)]),
        Way(6, {"highway": "tertiary"},
            [(61, 0.10, 0.60, False), (62, 0.20, 0.60)]),
        Way(7, {"highway": "residential", "surface": "dirt"},
            [(71, 2.00, 2.00), (72, 2.10, 2.10)]),
        Way(8, {"highway": "service", "service": "parking_aisle",
                "access": "permissive", "surface": "paved"},
            [(81, 0.10, 0.70), (82, 0.20, 0.70)]),
        Way(9, {"highway": "track", "tracktype": "grade2", "surface": "gravel",
                "smoothness": "intermediate", "motorcar": "destination"},
            [(91, 0.10, 0.80), (92, 0.20, 0.80)]),
        Way(10, {"highway": "primary", "access:conditional": "no @ (night)"},
            [(101, 0.10, 0.90), (102, 0.20, 0.90)]),
        Way(11, {"highway": "services", "area": "yes"},
            [(111, 0.10, 0.10), (112, 0.20, 0.10), (113, 0.20, 0.20), (111, 0.10, 0.10)]),
        Way(12, {"name": "not a highway way"},
            [(121, 0.10, 0.40), (122, 0.20, 0.40)]),
    ]
    for way in cases:
        collector.way(way)

    report = collector.highway_class_accounting_report()
    source = report["sourcePbfTagDimensionsByHighway"]
    regional = report["regionalTagDimensionsByHighway"]
    regional_geometry = report["regionalGeometryDimensionsByHighway"]

    # Source dimensions include all highway ways, with an explicit (missing) bucket.
    assert source["motorway"]["surface"] == {"asphalt": 1}
    assert source["motorway"]["motor_vehicle"] == {"yes": 1}
    assert source["platform"]["surface"] == {"(missing)": 1}
    assert source["platform"]["area"] == {"yes": 1}
    assert source["primary"]["access"] == {"private": 1, "(missing)": 2}
    assert source["track"]["tracktype"] == {"grade2": 1}
    assert source["track"]["motorcar"] == {"destination": 1}
    assert source["footway"]["surface"] == {"paved": 1}

    # Regional dimensions include only ways that passed existing eligibility and bbox gates.
    assert regional["motorway"]["surface"] == {"asphalt": 1}
    assert regional["service"]["service"] == {"parking_aisle": 1}
    assert regional["service"]["surface"] == {"paved": 1}
    assert regional["track"]["tracktype"] == {"grade2": 1}
    assert regional["track"]["surface"] == {"gravel": 1}
    assert regional["track"]["motorcar"] == {"destination": 1}
    assert regional["services"]["area"] == {"yes": 1}
    assert "footway" not in regional
    assert "primary" not in regional
    assert "tertiary" not in regional
    assert "residential" not in regional
    assert report["highwayClassAccounting"]["sourcePbfWaysWithoutHighwayTagSeen"] == 1

    # Regional closed-way geometry always reconciles with retained ways and keeps missing area explicit.
    assert regional_geometry["services"]["closedWay"] == {"yes": 1}
    assert regional_geometry["services"]["areaTag"] == {"yes": 1}
    assert regional_geometry["services"]["closedWayByAreaTag"] == {"closed=yes|area=yes": 1}
    assert regional_geometry["motorway"]["closedWay"] == {"no": 1}
    assert regional_geometry["motorway"]["areaTag"] == {"(missing)": 1}

    # Every per-highway source and regional dimension accounts for exactly one value per way.
    seen = report["highwayClassAccounting"]["sourcePbfHighwayWaysSeen"]
    retained = report["highwayClassAccounting"]["regionalAndGraph"]["retainedInRegionalBBox"]
    tag_keys = tuple(source["motorway"].keys())
    for highway, count in seen.items():
        assert set(source[highway]) == set(tag_keys)
        for values in source[highway].values():
            assert sum(values.values()) == count
    for highway, count in retained.items():
        for values in regional[highway].values():
            assert sum(values.values()) == count
        for values in regional_geometry[highway].values():
            assert sum(values.values()) == count

    print("PASS: PBF-wide and regional highway x tag/value cross-tabs reconcile; regional closed-way/area dimensions match retained ways")


if __name__ == "__main__":
    main()
