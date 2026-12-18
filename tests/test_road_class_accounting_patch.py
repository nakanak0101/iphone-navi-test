#!/usr/bin/env python3
from __future__ import annotations

import argparse
import importlib.util
import sys
import tempfile
import types
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apply_road_class_accounting_patch import patch_app_dir  # noqa: E402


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
    spec = importlib.util.spec_from_file_location("audited_build_region", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", type=Path, help="Use an already-extracted source tree instead of the repository archive")
    args = parser.parse_args()
    temp_context = tempfile.TemporaryDirectory(prefix="navi-road-class-accounting-") if args.app_dir is None else None
    try:
        if args.app_dir is None:
            target = Path(temp_context.name)
            archive = ROOT / "iphone_navi_v1_6.zip"
            with zipfile.ZipFile(archive) as package:
                package.extractall(target)
            app_dir = target / "iphone_navi_v1_6"
            from apply_restriction_accounting_patch import patch_app_dir as patch_restrictions
            from apply_routing_barrier_patch import apply as patch_barriers
            patch_barriers(app_dir)
            assert patch_restrictions(app_dir), "restriction accounting baseline patch must apply"
        else:
            app_dir = args.app_dir

        builder_path = app_dir / "tools" / "build_region.py"
        before = builder_path.read_text(encoding="utf-8")
        was_patched = "def highway_class_accounting_report(self):" in before
        changed = patch_app_dir(app_dir)
        assert changed is (not was_patched), "road-class patch state did not match expected idempotent behavior"
        first = builder_path.read_text(encoding="utf-8")
        assert patch_app_dir(app_dir) is False, "road-class patch must be idempotent"
        assert builder_path.read_text(encoding="utf-8") == first
        compile(first, str(builder_path), "exec")
        assert (before != first) is (not was_patched)
        for marker in (
            "sourcePbfWaysSeen", "excludedByHighwayExclusion", "rejectedByAccess",
            "rejectedByOneway", "rejectedByInsufficientGeometry", "outsideRegionalBBox",
            "retainedInRegionalBBox", "compiledDirectedEdges", "highwayClassAccounting",
        ):
            assert marker in first, marker

        module = load_builder(app_dir)
        collector = module.Collector(PolygonStub())
        cases = [
            Way(1, {"highway": "motorway", "surface": "asphalt", "motor_vehicle": "yes"}, [(11, 0.10, 0.10), (12, 0.20, 0.10)]),
            Way(2, {"highway": "platform"}, [(21, 0.10, 0.20), (22, 0.20, 0.20)]),
            Way(3, {"highway": "footway"}, [(31, 0.10, 0.30), (32, 0.20, 0.30)]),
            Way(4, {"highway": "primary", "access": "private", "area": "no"}, [(41, 0.10, 0.40), (42, 0.20, 0.40)]),
            Way(5, {"highway": "primary", "oneway": "reversible"}, [(51, 0.10, 0.50), (52, 0.20, 0.50)]),
            Way(6, {"highway": "tertiary"}, [(61, 0.10, 0.60, False), (62, 0.20, 0.60)]),
            Way(7, {"highway": "residential"}, [(71, 2.00, 2.00), (72, 2.10, 2.10)]),
            Way(8, {"highway": "service", "service": "parking_aisle", "access": "permissive", "surface": "paved"}, [(81, 0.10, 0.70), (82, 0.20, 0.70)]),
            Way(9, {"highway": "track", "tracktype": "grade2", "surface": "gravel", "smoothness": "intermediate", "motorcar": "destination"}, [(91, 0.10, 0.80), (92, 0.20, 0.80)]),
            Way(10, {"highway": "primary", "access:conditional": "no @ (night)"}, [(101, 0.10, 0.90), (102, 0.20, 0.90)]),
            Way(11, {"name": "non-highway way"}, [(111, 0.10, 0.90), (112, 0.20, 0.90)]),
        ]
        for way in cases:
            collector.way(way)

        rules = module
        for way_id, tags, coordinates in collector.ways:
            _, directed_edges = rules.compile_way_segments(
                way_id, tags, coordinates, lambda lon, lat: True
            )
            collector.record_compiled_way(tags, directed_edges)

        report = collector.highway_class_accounting_report()
        assert report["sourcePbfHighwayWaysSeenTotal"] == 10
        assert report["sourcePbfWaysWithoutHighwayTagSeen"] == 1
        assert report["sourcePbfHighwayWaysSeen"] == {
            "footway": 1, "motorway": 1, "platform": 1, "primary": 3,
            "residential": 1, "service": 1, "tertiary": 1, "track": 1,
        }
        dispositions = report["sourcePbfDispositionCounts"]
        assert dispositions["excludedByHighwayExclusion"] == {"footway": 1}
        assert dispositions["rejectedByAccess"] == {"primary": 2}
        assert dispositions["rejectedByOneway"] == {"primary": 1}
        assert dispositions["rejectedByInsufficientGeometry"] == {"tertiary": 1}
        assert dispositions["outsideRegionalBBox"] == {"residential": 1}
        assert dispositions["retainedInRegionalBBox"] == {
            "motorway": 1, "platform": 1, "service": 1, "track": 1,
        }
        regional = report["regionalAndGraph"]
        assert regional["compiledDirectedEdges"] == {
            "motorway": 1, "platform": 2, "service": 2, "track": 2,
        }
        assert report["serviceSubtype"]["serviceSubtypeSourceWaysSeen"] == {"parking_aisle": 1}
        assert report["serviceSubtype"]["serviceSubtypeRetainedWays"] == {"parking_aisle": 1}
        assert report["serviceSubtype"]["serviceSubtypeCompiledDirectedEdges"] == {"parking_aisle": 2}
        assert report["tracktype"]["tracktypeSourceWaysSeen"] == {"grade2": 1}
        assert report["tracktype"]["tracktypeCompiledDirectedEdges"] == {"grade2": 2}
        dimensions = report["sourcePbfTagDimensions"]
        assert dimensions["surface"] == {"asphalt": 1, "gravel": 1, "paved": 1}
        assert dimensions["smoothness"] == {"intermediate": 1}
        assert dimensions["motor_vehicle"] == {"yes": 1}
        assert dimensions["motorcar"] == {"destination": 1}
        assert dimensions["access"] == {"permissive": 1, "private": 1}
        assert dimensions["oneway"] == {"reversible": 1}
        assert dimensions["access:conditional"] == {"no @ (night)": 1}
        assert dimensions["area"] == {"no": 1}

        collector.record_compiled_way({"highway": "track", "tracktype": "grade2"}, [])
        refreshed = collector.highway_class_accounting_report()
        assert refreshed["regionalAndGraph"]["retainedInRegionalBBoxZeroEdgeWays"] == {"track": 1}
        print("PASS: highway class source counts reconcile to mutually exclusive dispositions; regional ways and compiled directed edges are separate")
    finally:
        if temp_context is not None:
            temp_context.cleanup()


if __name__ == "__main__":
    main()
