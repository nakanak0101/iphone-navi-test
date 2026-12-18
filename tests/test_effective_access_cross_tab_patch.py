#!/usr/bin/env python3
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apply_effective_access_cross_tab_patch import patch_build_region  # noqa: E402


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
    spec = importlib.util.spec_from_file_location("effective_access_builder", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def decode_joint(rows):
    return {tuple(row["tuple"]): row["count"] for row in rows}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", required=True, type=Path)
    args = parser.parse_args()
    builder_path = args.app_dir / "tools" / "build_region.py"
    source = builder_path.read_text(encoding="utf-8")
    updated = patch_build_region(source)
    assert updated == source, "effective-access patch must be idempotent after application"
    compile(source, str(builder_path), "exec")

    module = load_builder(args.app_dir)
    collector = module.Collector(PolygonStub())
    cases = [
        # track: explicit destination is currently accepted; its terminal-only meaning is retained in the diagnostic.
        Way(1, {"highway": "track", "tracktype": "grade2", "surface": "gravel",
                "motorcar": "destination"},
            [(11, 0.10, 0.10), (12, 0.20, 0.10)]),
        # Most-specific motorcar permission overrides generic access=no.
        Way(2, {"highway": "track", "tracktype": "grade4", "surface": "gravel",
                "access": "no", "motorcar": "yes"},
            [(21, 0.10, 0.20), (22, 0.20, 0.20)]),
        # motor_vehicle is selected before generic access.
        Way(3, {"highway": "track", "tracktype": "grade4", "surface": "dirt",
                "access": "no", "motor_vehicle": "yes"},
            [(31, 0.10, 0.30), (32, 0.20, 0.30)]),
        # Specific motorcar=no overrides generic access=yes and is rejected.
        Way(4, {"highway": "track", "tracktype": "grade3", "surface": "asphalt",
                "access": "yes", "motorcar": "no"},
            [(41, 0.10, 0.40), (42, 0.20, 0.40)]),
        Way(5, {"highway": "track", "tracktype": "grade5", "surface": "unpaved",
                "access": "private"},
            [(51, 0.10, 0.50), (52, 0.20, 0.50)]),
        # Current access_allowed rejects by key presence, even for an empty conditional value.
        Way(6, {"highway": "track", "tracktype": "grade1", "surface": "ground",
                "access:conditional": ""},
            [(61, 0.10, 0.60), (62, 0.20, 0.60)]),
        # Missing explicit access is accepted by the current helper.
        Way(7, {"highway": "track", "tracktype": "grade1", "surface": "asphalt"},
            [(71, 0.10, 0.70), (72, 0.20, 0.70)]),
        # Out-of-bbox way appears in source tables but not regional tables.
        Way(8, {"highway": "track", "tracktype": "grade2", "surface": "gravel",
                "motorcar": "yes"},
            [(81, 2.00, 2.00), (82, 2.10, 2.10)]),
        # Service joint combinations.
        Way(9, {"highway": "service", "service": "alley", "surface": "asphalt",
                "access": "no", "motorcar": "yes"},
            [(91, 0.10, 0.10), (92, 0.20, 0.10)]),
        Way(10, {"highway": "service", "service": "parking_aisle", "surface": "gravel",
                 "motor_vehicle": "customers"},
            [(101, 0.10, 0.20), (102, 0.20, 0.20)]),
        Way(11, {"highway": "service", "service": "driveway", "surface": "dirt",
                 "access": "private"},
            [(111, 0.10, 0.30), (112, 0.20, 0.30)]),
        Way(12, {"highway": "service", "surface": "paved", "access": "delivery"},
            [(121, 0.10, 0.40), (122, 0.20, 0.40)]),
        Way(13, {"highway": "service"},
            [(131, 0.10, 0.50), (132, 0.20, 0.50)]),
        Way(14, {"highway": "service", "service": "alley", "surface": "asphalt",
                 "access": "yes", "motor_vehicle": "no"},
            [(141, 0.10, 0.60), (142, 0.20, 0.60)]),
    ]
    for way in cases:
        collector.way(way)

    report = collector.highway_class_accounting_report()
    src = report["sourcePbfEffectiveAccessByHighway"]
    reg = report["regionalEffectiveAccessByHighway"]
    src_track = decode_joint(report["sourceTrackSurfaceEffectiveAccessJoint"])
    reg_track = decode_joint(report["regionalTrackSurfaceEffectiveAccessJoint"])
    src_service = decode_joint(report["sourceServiceSurfaceEffectiveAccessJoint"])
    reg_service = decode_joint(report["regionalServiceSurfaceEffectiveAccessJoint"])

    # Exact source and regional summaries reconcile to all ways for each highway.
    seen = report["sourcePbfHighwayWaysSeen"]
    retained = report["regionalAndGraph"]["retainedInRegionalBBox"]
    for highway, count in seen.items():
        assert sum(item["count"] for item in src[highway]) == count
    for highway, count in retained.items():
        assert sum(item["count"] for item in reg[highway]) == count

    assert sum(src_track.values()) == seen["track"] == 8
    assert sum(reg_track.values()) == retained["track"] == 4
    assert sum(src_service.values()) == seen["service"] == 6
    assert sum(reg_service.values()) == retained["service"] == 4

    # Exact key precedence and current-helper decisions are visible in tuple records:
    # [tracktype, surface, selectedKey, selectedValue, conditionalKeys, decision]
    assert reg_track[("grade2", "gravel", "motorcar", "destination", "(none)", "allowed_by_current_helper")] == 1
    assert reg_track[("grade4", "gravel", "motorcar", "yes", "(none)", "allowed_by_current_helper")] == 1
    assert reg_track[("grade4", "dirt", "motor_vehicle", "yes", "(none)", "allowed_by_current_helper")] == 1
    assert reg_track[("grade1", "asphalt", "(none)", "(missing)", "(none)", "allowed_no_explicit_access")] == 1
    assert src_track[("grade3", "asphalt", "motorcar", "no", "(none)", "rejected_by_current_helper")] == 1
    assert src_track[("grade5", "unpaved", "access", "private", "(none)", "rejected_by_current_helper")] == 1
    assert src_track[("grade1", "ground", "(none)", "(missing)", "access:conditional", "rejected_conditional_key_present")] == 1
    assert src_track[("grade2", "gravel", "motorcar", "yes", "(none)", "allowed_by_current_helper")] == 1

    # [serviceSubtype, surface, selectedKey, selectedValue, conditionalKeys, decision]
    assert reg_service[("alley", "asphalt", "motorcar", "yes", "(none)", "allowed_by_current_helper")] == 1
    assert reg_service[("parking_aisle", "gravel", "motor_vehicle", "customers", "(none)", "allowed_by_current_helper")] == 1
    assert reg_service[("(missing)", "paved", "access", "delivery", "(none)", "allowed_by_current_helper")] == 1
    assert reg_service[("(missing)", "(missing)", "(none)", "(missing)", "(none)", "allowed_no_explicit_access")] == 1
    assert src_service[("driveway", "dirt", "access", "private", "(none)", "rejected_by_current_helper")] == 1
    assert src_service[("alley", "asphalt", "motor_vehicle", "no", "(none)", "rejected_by_current_helper")] == 1

    print("PASS: effective access uses the exact routing_rules precedence/conditional behavior; source and regional joint-tag tables reconcile for track and service")


if __name__ == "__main__":
    main()
