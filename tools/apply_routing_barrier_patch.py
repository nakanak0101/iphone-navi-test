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
        if "self.road_ways_compiled = 0" in source:
            source = source.replace("self.road_ways_compiled = 0", "self.road_ways_compiled = 0\n        self.blocked_barrier_nodes = set()", 1)
        elif "self.unsupported_oneway_ways=0" in source:
            source = source.replace("self.unsupported_oneway_ways=0", "self.unsupported_oneway_ways=0;self.blocked_barrier_nodes=set()", 1)
        else:
            raise SystemExit("Collector initialization anchor not found")
    if "self.blocked_barrier_nodes.add" not in source:
        if "if not self.prepared.covers(Point(lon, lat)):" in source:
            source = source.replace(
                "if not self.prepared.covers(Point(lon, lat)):\n            return",
                "if not self.prepared.covers(Point(lon, lat)):\n            return\n        if barrier_blocks_motor_vehicle(tags):\n            self.blocked_barrier_nodes.add(str(n.id))", 1)
        elif "if self.poly.covers(Point(lon,lat)):" in source:
            source = source.replace(
                "if self.poly.covers(Point(lon,lat)):\n",
                "if self.poly.covers(Point(lon,lat)):\n            if barrier_blocks_motor_vehicle(tags): self.blocked_barrier_nodes.add(str(n.id))\n", 1)
        else:
            raise SystemExit("Collector node geometry anchor not found")
    if "str(n.ref) in self.blocked_barrier_nodes" not in source:
        if "if n.location.valid():coords.append((n.ref,n.location.lon,n.location.lat))" in source:
            source = source.replace(
                "if n.location.valid():coords.append((n.ref,n.location.lon,n.location.lat))\n            else:coords.append(None)",
                "if n.location.valid() and str(n.ref) not in self.blocked_barrier_nodes:coords.append((n.ref,n.location.lon,n.location.lat))\n            else:coords.append(None)", 1)
        elif "coords.append((n.ref, n.location.lon, n.location.lat))" in source:
            source = source.replace(
                "coords.append((n.ref, n.location.lon, n.location.lat))",
                "if str(n.ref) in self.blocked_barrier_nodes:\n                    coords.append(None)\n                else:\n                    coords.append((n.ref, n.location.lon, n.location.lat))", 1)
        else:
            raise SystemExit("Way coordinate anchor not found")
    if '"blockedBarrierNodes"' not in source:
        if '"unsupportedOnewayWaysSkipped":h.unsupported_oneway_ways,' in source:
            source = source.replace(
                '"unsupportedOnewayWaysSkipped":h.unsupported_oneway_ways,',
                '"unsupportedOnewayWaysSkipped":h.unsupported_oneway_ways,\n       "blockedBarrierNodes":len(h.blocked_barrier_nodes),', 1)
        if '"unsupportedOneWayWaysSkipped":h.unsupported_oneway_ways}' in source:
            source = source.replace(
                '"unsupportedOneWayWaysSkipped":h.unsupported_oneway_ways}',
                '"unsupportedOneWayWaysSkipped":h.unsupported_oneway_ways,"blockedBarrierNodes":len(h.blocked_barrier_nodes)}', 1)
        if '"barrier nodes and vehicle-specific dimensions/weight limits are not yet modeled"' in source:
            source = source.replace(
                '"barrier nodes and vehicle-specific dimensions/weight limits are not yet modeled"',
                '"selected physical barrier nodes are removed from car routing; complex barrier/access combinations need validation; vehicle-specific dimensions/weight limits are not yet modeled"', 1)
    builder.write_text(source, encoding="utf-8")

    tests = app / "tests/routing_rules_test.py"
    source = tests.read_text(encoding="utf-8")
    if "barrier_blocks_motor_vehicle" not in source:
        source = source.replace(
            "from routing_rules import access_allowed, oneway_direction, speed_kmh, compile_way_segments, compile_turn_restriction",
            "from routing_rules import access_allowed, oneway_direction, speed_kmh, compile_way_segments, compile_turn_restriction, barrier_blocks_motor_vehicle", 1)
        source = source.replace("    def test_speed(self):", '''    def test_barrier_nodes(self):
        self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"bollard"}))
        self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"cycle_barrier"}))
        self.assertFalse(barrier_blocks_motor_vehicle({"barrier":"bollard", "motor_vehicle":"yes"}))
        self.assertFalse(barrier_blocks_motor_vehicle({"barrier":"gate"}))
        self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"gate", "motor_vehicle":"no"}))
        self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"gate", "access":"private"}))
        self.assertFalse(barrier_blocks_motor_vehicle({"highway":"traffic_signals"}))
        _, edges = compile_way_segments("barrier-test", {"highway":"residential"},
            [("A",139.0,35.0), None, ("C",139.02,35.0)], lambda *_: True)
        self.assertEqual(edges, [])

    def test_speed(self):''', 1)
        tests.write_text(source, encoding="utf-8")
    print("Applied V1.6.2 car-barrier routing patch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", required=True, type=Path)
    apply(parser.parse_args().app_dir.resolve())
