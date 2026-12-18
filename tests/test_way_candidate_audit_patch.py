#!/usr/bin/env python3
from __future__ import annotations

import argparse
import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apply_way_candidate_audit_patch import patch_build_region  # noqa: E402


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
    spec = importlib.util.spec_from_file_location("way_candidate_audit_builder", path)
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
    assert updated == source, "way-candidate audit patch must be idempotent after application"
    compile(source, str(builder_path), "exec")

    module = load_builder(args.app_dir)
    collector = module.Collector(PolygonStub())
    cases = [
        Way(9001, {"highway":"busway","oneway":"yes"},
            [(1,0.10,0.10),(2,0.20,0.10)]),
        Way(9002, {"highway":"track","tracktype":"grade5","surface":"mud",
                   "access":"destination"},
            [(3,0.10,0.20),(4,0.20,0.20)]),
        Way(9003, {"highway":"service","service":"parking_aisle","area":"yes",
                   "access":"customers"},
            [(5,0.10,0.30),(6,0.20,0.30),(7,0.20,0.40),(5,0.10,0.30)]),
        Way(9004, {"highway":"services","area":"yes"},
            [(8,0.10,0.50),(9,0.20,0.50),(10,0.20,0.60),(8,0.10,0.50)]),
        Way(9005, {"highway":"corridor"},
            [(11,0.10,0.70),(12,0.20,0.70)]),
        Way(9006, {"highway":"residential","surface":"asphalt"},
            [(13,0.10,0.80),(14,0.20,0.80)]),
        Way(9007, {"highway":"track","tracktype":"grade1","surface":"asphalt"},
            [(15,0.10,0.90),(16,0.20,0.90)]),
    ]
    for way in cases:
        collector.way(way)

    report = collector.highway_class_accounting_report()
    audit = report["regionalWayCandidateAudit"]
    samples = audit["sampledWaysByHighway"]

    assert audit["scope"] == "regional_bbox_retained_ways_only"
    assert audit["reasonsAreOverlapping"] is True
    assert audit["candidateWaysByHighway"]["busway"] == 1
    assert "implied_bus_only_access_review" in samples["busway"][0]["reasonCodes"]
    assert audit["candidateWaysByHighway"]["track"] == 1
    track = samples["track"][0]
    assert track["wayId"] == "9002"
    assert set(track["reasonCodes"]) == {
        "purpose_limited_access_review",
        "tracktype_grade3_plus_review",
        "nonsealed_surface_review",
    }
    assert track["effectiveAccess"]["selectedKey"] == "access"
    assert track["effectiveAccess"]["selectedValue"] == "destination"
    assert audit["candidateWaysByHighway"]["service"] == 1
    service = samples["service"][0]
    assert service["wayId"] == "9003"
    assert "closed_area_service_geometry_review" in service["reasonCodes"]
    assert "purpose_limited_access_review" in service["reasonCodes"]
    assert audit["candidateWaysByHighway"]["services"] == 1
    assert "feature_or_nonroad_highway_review" in samples["services"][0]["reasonCodes"]
    assert audit["candidateWaysByHighway"]["corridor"] == 1
    assert "feature_or_nonroad_highway_review" in samples["corridor"][0]["reasonCodes"]
    assert "residential" not in audit["candidateWaysByHighway"]
    assert "9006" not in {row["wayId"] for rows in samples.values() for row in rows}

    # A sample cap limits stored way details but never suppresses complete counters.
    collector.regional_way_candidate_sample_limit = 2
    for idx in range(100):
        collector._record_regional_way_candidate_audit(
            str(10000+idx),
            {"highway":"busway"},
            [(idx,0.1,0.1),(idx+1,0.2,0.2)],
            "no",
        )
    capped = collector._regional_way_candidate_audit_report()
    assert len(capped["sampledWaysByHighway"]["busway"]) == 2
    assert capped["truncatedSampleCountsByHighway"]["busway"] == 99
    assert capped["candidateWaysByHighway"]["busway"] == 101

    print("PASS: bounded regional way-ID attribution is diagnostic-only, reason-coded, and sample-capped")
    

if __name__ == "__main__":
    main()
