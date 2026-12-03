#!/usr/bin/env python3
"""Apply the V1.6.2 car-barrier patch to the extracted regional source tree."""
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
    if "def barrier_blocks_motor_vehicle" not in rules.read_text(encoding="utf-8"):
        replace_once(rules, "def oneway_direction(tags: dict) -> str:\n", '''def barrier_blocks_motor_vehicle(tags: dict) -> bool:
    """Conservatively identify physical OSM barriers that block car routing."""
    barrier = str(tags.get("barrier", "")).strip().lower()
    if not barrier:
        return False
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
        source = source.replace(
            "from routing_rules import access_allowed, oneway_direction, speed_kmh, EXCLUDED, compile_way_segments, compile_turn_restriction",
            "from routing_rules import access_allowed, oneway_direction, speed_kmh, EXCLUDED, compile_way_segments, compile_turn_restriction, barrier_blocks_motor_vehicle",
            1)
    if "self.blocked_barrier_nodes" not in source:
        source = source.replace(
            "self.unsupported_oneway_ways=0",
            "self.unsupported_oneway_ways=0;self.blocked_barrier_nodes=set()",
            1)
        if "self.blocked_barrier_nodes" not in source:
            raise SystemExit("Collector initialization anchor not found")

    if "self.blocked_barrier_nodes.add" not in source:
        old = '''        if self.poly.covers(Point(lon,lat)):
            category=(tags.get("amenity")'''
        new = '''        if self.poly.covers(Point(lon,lat)):
            if barrier_blocks_motor_vehicle(tags):
                self.blocked_barrier_nodes.add(str(n.id))
            category=(tags.get("amenity")'''
        replace_once(builder, old, new)
        source = builder.read_text(encoding="utf-8")

    # Keep original coords for POI/address representative points. Only the
    # routing copy gets split at blocked barrier nodes.
    if "routing_coords = [None if c is not None and str(c[0]) in self.blocked_barrier_nodes else c" not in source:
        old = '''        way_nodes,way_edges=compile_way_segments(
            way_id,tags,coords,lambda lon,lat: poly.covers(Point(lon,lat)))'''
        new = '''        routing_coords = [None if c is not None and str(c[0]) in h.blocked_barrier_nodes else c
                          for c in coords]
        way_nodes,way_edges=compile_way_segments(
            way_id,tags,routing_coords,lambda lon,lat: poly.covers(Point(lon,lat)))'''
        if source.count(old) < 1:
            raise SystemExit("Way coordinate anchor not found")
        source = source.replace(old, new, 1)
        builder.write_text(source, encoding="utf-8")
        source = builder.read_text(encoding="utf-8")

    if '"blockedBarrierNodes"' not in source:
        old = '''       "unsupportedOnewayWaysSkipped":h.unsupported_oneway_ways}'''
        new = '''       "unsupportedOnewayWaysSkipped":h.unsupported_oneway_ways,
       "blockedBarrierNodes":len(h.blocked_barrier_nodes)}'''
        if source.count(old) != 2:
            raise SystemExit(f"Build report anchor mismatch: expected 2 occurrences, found {source.count(old)}")
        # The same counter appears in graph metadata and the top-level report;
        # add the dedicated metric only to the report block.
        marker = 'report={"region":args.region'
        before, sep, after = source.partition(marker)
        if not sep:
            raise SystemExit("Build report block not found")
        if old not in after:
            raise SystemExit("Build report counter anchor not found")
        after = after.replace(old, new, 1)
        source = before + sep + after
        builder.write_text(source, encoding="utf-8")
        source = builder.read_text(encoding="utf-8")

    if '"selected physical barrier nodes are removed from car routing' not in source:
        source = source.replace(
            '"barrier nodes and vehicle-specific dimensions/weight limits are not yet modeled"',
            '"selected physical barrier nodes are removed from car routing; PBF callback ordering and complex barrier/access combinations require validation; vehicle-specific dimensions/weight limits are not yet modeled"',
            1)
    builder.write_text(source, encoding="utf-8")

    tests = app / "tests/routing_rules_test.py"
    test_source = tests.read_text(encoding="utf-8")
    if "barrier_blocks_motor_vehicle" not in test_source:
        test_source = test_source.replace(
            "from routing_rules import access_allowed, oneway_direction, speed_kmh, compile_way_segments, compile_turn_restriction",
            "from routing_rules import access_allowed, oneway_direction, speed_kmh, compile_way_segments, compile_turn_restriction, barrier_blocks_motor_vehicle",
            1)
        test_source = test_source.replace("    def test_speed(self):", '''    def test_barrier_nodes(self):
        self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"bollard"}))
        self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"cycle_barrier"}))
        self.assertFalse(barrier_blocks_motor_vehicle({"barrier":"bollard", "motor_vehicle":"yes"}))
        self.assertFalse(barrier_blocks_motor_vehicle({"barrier":"gate"}))
        self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"gate", "motor_vehicle":"no"}))
        self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"gate", "access":"private"}))
        self.assertFalse(barrier_blocks_motor_vehicle({"highway":"traffic_signals"}))

    def test_speed(self):''', 1)
        tests.write_text(test_source, encoding="utf-8")
    print("Applied V1.6.2 car-barrier routing patch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", required=True, type=Path)
    apply(parser.parse_args().app_dir.resolve())
