#!/usr/bin/env python3
"""Apply the V1.6.2 car-barrier patch to the extracted regional source tree."""
from __future__ import annotations
import argparse
from pathlib import Path


def replace_once(path: Path, old: str, new: str) -> None:
    source = path.read_text(encoding="utf-8")
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"Patch anchor mismatch in {path}: expected 1, found {count}")
    path.write_text(source.replace(old, new, 1), encoding="utf-8")


def apply(app: Path) -> None:
    rules = app / "tools/routing_rules.py"
    text = rules.read_text(encoding="utf-8")
    if "def barrier_blocks_motor_vehicle" not in text:
        replace_once(rules, "def oneway_direction(tags: dict) -> str:\n", '''def barrier_blocks_motor_vehicle(tags: dict) -> bool:
    """Identify physical barriers closed to motor vehicles."""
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
    import_old = "from routing_rules import access_allowed, oneway_direction, speed_kmh, EXCLUDED, compile_way_segments, compile_turn_restriction"
    import_new = import_old + ", barrier_blocks_motor_vehicle"
    import_lines = [line for line in source.splitlines() if line.startswith("from routing_rules import ")]
    if not import_lines:
        raise SystemExit("routing_rules import line not found")
    if "barrier_blocks_motor_vehicle" not in import_lines[0]:
        replace_once(builder, import_old, import_new)
        source = builder.read_text(encoding="utf-8")

    # Initialize the set in Collector.__init__; do not use a global substring
    # test because references in node()/way() do not imply initialization.
    if "class Collector" not in source:
        raise SystemExit("Collector class not found")
    constructor_anchor = "self.unsupported_oneway_ways=0"
    init_statement = "self.blocked_barrier_nodes=set()"
    if init_statement not in source:
        replace_once(builder, constructor_anchor, constructor_anchor + ";" + init_statement)
        source = builder.read_text(encoding="utf-8")
    constructor_start = source.index("class Collector")
    constructor_end = source.index("    def node", constructor_start)
    constructor = source[constructor_start:constructor_end]
    if init_statement not in constructor:
        raise SystemExit("blocked_barrier_nodes initialization did not land inside Collector.__init__")

    node_anchor = '''        if self.poly.covers(Point(lon,lat)):
            category=(tags.get("amenity")'''
    node_insert = '''        if self.poly.covers(Point(lon,lat)):
            if barrier_blocks_motor_vehicle(tags):
                self.blocked_barrier_nodes.add(str(n.id))
            category=(tags.get("amenity")'''
    if "self.blocked_barrier_nodes.add(str(n.id))" not in source:
        replace_once(builder, node_anchor, node_insert)
        source = builder.read_text(encoding="utf-8")

    # Preserve source coordinates for POI/address indexes; split routing only.
    way_anchor = '''        way_nodes,way_edges=compile_way_segments(
            way_id,tags,coords,lambda lon,lat: poly.covers(Point(lon,lat)))'''
    way_insert = '''        routing_coords = [None if c is not None and str(c[0]) in h.blocked_barrier_nodes else c
                          for c in coords]
        way_nodes,way_edges=compile_way_segments(
            way_id,tags,routing_coords,lambda lon,lat: poly.covers(Point(lon,lat)))'''
    if "routing_coords =" not in source:
        replace_once(builder, way_anchor, way_insert)
        source = builder.read_text(encoding="utf-8")

    # PBF handler order must not silently leave barrier ids unknown.
    required = ("self.blocked_barrier_nodes.add(str(n.id))",
                "h.blocked_barrier_nodes else c", "routing_coords =")
    routing_imports = [line for line in source.splitlines()
                       if line.startswith("from routing_rules import ")]
    if not routing_imports:
        raise SystemExit("routing_rules import line not found")
    if "barrier_blocks_motor_vehicle" not in routing_imports[0]:
        # Some archive revisions may use a longer or reformatted import list.
        line = routing_imports[0]
        if "compile_turn_restriction" in line:
            replace_once(builder, line, line.rstrip() + ", barrier_blocks_motor_vehicle")
            source = builder.read_text(encoding="utf-8")
        else:
            raise SystemExit("Cannot safely extend routing_rules import line: " + line)
        routing_imports = [line for line in source.splitlines()
                           if line.startswith("from routing_rules import ")]
    if "barrier_blocks_motor_vehicle" not in routing_imports[0]:
        raise SystemExit("barrier helper import verification failed")
    missing = [x for x in required if x not in source]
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
        anchor = "    def test_speed(self):"
        tests_block = '''    def test_barrier_nodes(self):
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
        if anchor not in test_source:
            raise SystemExit("Routing test insertion anchor not found")
        test_source = test_source.replace(anchor, tests_block, 1)
        tests.write_text(test_source, encoding="utf-8")
    print("Applied V1.6.2 car-barrier routing patch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", required=True, type=Path)
    apply(parser.parse_args().app_dir.resolve())
