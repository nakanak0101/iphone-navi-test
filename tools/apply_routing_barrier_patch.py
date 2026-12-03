#!/usr/bin/env python3
"""Apply the V1.6.2 car-barrier routing patch to the extracted source tree."""
from __future__ import annotations
import argparse
from pathlib import Path


def replace_once(path: Path, old: str, new: str) -> None:
    source = path.read_text(encoding="utf-8")
    if new in source:
        return
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"Patch anchor mismatch in {path}: expected 1, found {count}")
    path.write_text(source.replace(old, new, 1), encoding="utf-8")


def apply(app: Path) -> None:
    rules = app / "tools/routing_rules.py"
    text = rules.read_text(encoding="utf-8")
    if "def barrier_blocks_motor_vehicle" not in text:
        replace_once(rules, "def oneway_direction(tags: dict) -> str:\n", '''def barrier_blocks_motor_vehicle(tags: dict) -> bool:
    """Return True only for barriers explicitly or conventionally closed to cars."""
    barrier = str(tags.get("barrier", "")).strip().lower()
    if not barrier:
        return False
    # More specific access tags override generic access. A positive permission
    # means the physical barrier must not disconnect the road graph.
    for key in ("motorcar", "motor_vehicle", "vehicle", "access"):
        value = str(tags.get(key, "")).strip().lower()
        if value:
            return value in DENIED
    return barrier in {
        "bollard", "block", "bus_trap", "cycle_barrier", "jersey_barrier",
        "kissing_gate", "stile", "sump_buster", "chain",
    }


def oneway_direction(tags: dict) -> str:
''')

    builder = app / "tools/build_region.py"
    source = builder.read_text(encoding="utf-8")
    if "barrier_blocks_motor_vehicle" not in source:
        old_import = "from routing_rules import access_allowed, oneway_direction, speed_kmh, EXCLUDED, compile_way_segments, compile_turn_restriction"
        new_import = old_import + ", barrier_blocks_motor_vehicle"
        replace_once(builder, old_import, new_import)
        source = builder.read_text(encoding="utf-8")

    # Initialize state in Collector itself. Anchor to the class constructor,
    # not a version-specific counter spelling.
    if "self.blocked_barrier_nodes" not in source:
        old = "self.unsupported_oneway_ways=0"
        new = old + ";self.blocked_barrier_nodes=set()"
        replace_once(builder, old, new)
        source = builder.read_text(encoding="utf-8")
    if "self.blocked_barrier_nodes.add" not in source:
        old = '''        if self.poly.covers(Point(lon,lat)):
            category=(tags.get("amenity")'''
        new = '''        if self.poly.covers(Point(lon,lat)):
            if barrier_blocks_motor_vehicle(tags):
                self.blocked_barrier_nodes.add(str(n.id))
            category=(tags.get("amenity")'''
        replace_once(builder, old, new)
        source = builder.read_text(encoding="utf-8")

    if "routing_coords = [None if c is not None and str(c[0]) in h.blocked_barrier_nodes else c" not in source:
        old = '''        way_nodes,way_edges=compile_way_segments(
            way_id,tags,coords,lambda lon,lat: poly.covers(Point(lon,lat)))'''
        new = '''        routing_coords = [None if c is not None and str(c[0]) in h.blocked_barrier_nodes else c
                          for c in coords]
        way_nodes,way_edges=compile_way_segments(
            way_id,tags,routing_coords,lambda lon,lat: poly.covers(Point(lon,lat)))'''
        replace_once(builder, old, new)
        source = builder.read_text(encoding="utf-8")

    # Fail closed if any required transformation did not land.
    source = builder.read_text(encoding="utf-8")
    required = (
        "self.blocked_barrier_nodes=set()",
        "self.blocked_barrier_nodes.add(str(n.id))",
        "h.blocked_barrier_nodes else c",
        "barrier_blocks_motor_vehicle(tags)",
    )
    missing = [needle for needle in required if needle not in source]
    if missing:
        raise SystemExit("Barrier patch incomplete: " + ", ".join(missing))
    builder.write_text(source, encoding="utf-8")

    tests = app / "tests/routing_rules_test.py"
    test_source = tests.read_text(encoding="utf-8")
    if "barrier_blocks_motor_vehicle" not in test_source:
        old_import = "from routing_rules import access_allowed, oneway_direction, speed_kmh, compile_way_segments, compile_turn_restriction"
        new_import = old_import + ", barrier_blocks_motor_vehicle"
        if old_import not in test_source:
            raise SystemExit("Routing test import anchor not found")
        test_source = test_source.replace(old_import, new_import, 1)
        old_test_anchor = "    def test_speed(self):"
        new_tests = '''    def test_barrier_nodes(self):
        self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"bollard"}))
        self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"cycle_barrier"}))
        self.assertFalse(barrier_blocks_motor_vehicle({"barrier":"bollard", "motor_vehicle":"yes"}))
        self.assertFalse(barrier_blocks_motor_vehicle({"barrier":"gate"}))
        self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"gate", "motor_vehicle":"no"}))
        self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"gate", "access":"private"}))
        self.assertFalse(barrier_blocks_motor_vehicle({"highway":"traffic_signals"}))

    def test_barrier_splits_way(self):
        _, edges = compile_way_segments(
            "barrier-way", {"highway":"residential"},
            [("A",139.0,35.0), None, ("C",139.02,35.0)],
            lambda *_: True)
        self.assertEqual(edges, [])

    def test_speed(self):'''
        if old_test_anchor not in test_source:
            raise SystemExit("Routing test insertion anchor not found")
        test_source = test_source.replace(old_test_anchor, new_tests, 1)
        tests.write_text(test_source, encoding="utf-8")
    print("Applied V1.6.2 car-barrier routing patch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", required=True, type=Path)
    apply(parser.parse_args().app_dir.resolve())
