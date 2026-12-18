#!/usr/bin/env python3
from __future__ import annotations

import argparse
import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apply_closed_way_diagnostics_patch import patch_build_region  # noqa: E402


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
    spec = importlib.util.spec_from_file_location("closed_way_audit_builder", path)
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
    assert patch_build_region(source) == source, "geometry patch must be idempotent after application"
    compile(source, str(builder_path), "exec")

    module = load_builder(args.app_dir)
    collector = module.Collector(PolygonStub())
    collector.way(Way(
        1, {"highway": "services", "area": "yes"},
        [(11, 0.10, 0.10), (12, 0.20, 0.10), (13, 0.20, 0.20), (11, 0.10, 0.10)],
    ))
    collector.way(Way(
        2, {"highway": "residential", "area": "no"},
        [(21, 0.10, 0.30), (22, 0.20, 0.30)],
    ))
    collector.way(Way(
        3, {"highway": "rest_area"},
        [(31, 0.10, 0.40), (32, 0.20, 0.40), (33, 0.20, 0.50), (31, 0.10, 0.40)],
    ))

    report = collector.highway_class_accounting_report()
    geometry = report["sourcePbfGeometryDimensions"]
    assert geometry["services"]["closedWay"] == {"yes": 1}
    assert geometry["services"]["areaTag"] == {"yes": 1}
    assert geometry["services"]["closedWayByAreaTag"] == {"closed=yes|area=yes": 1}
    assert geometry["residential"]["closedWay"] == {"no": 1}
    assert geometry["residential"]["areaTag"] == {"no": 1}
    assert geometry["rest_area"]["closedWay"] == {"yes": 1}
    assert geometry["rest_area"]["areaTag"] == {"(missing)": 1}
    assert geometry["rest_area"]["closedWayByAreaTag"] == {"closed=yes|area=(missing)": 1}

    # All three ways remain in the collector: this diagnostic does not filter roads.
    assert len(collector.ways) == 3
    assert report["sourcePbfHighwayWaysSeenTotal"] == 3
    assert report["sourcePbfDispositionCounts"]["retainedInRegionalBBox"] == {
        "residential": 1, "rest_area": 1, "services": 1,
    }
    print("PASS: closed-way geometry and area tags are counted without changing way eligibility")


if __name__ == "__main__":
    main()
