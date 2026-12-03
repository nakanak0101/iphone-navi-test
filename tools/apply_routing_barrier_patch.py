#!/usr/bin/env python3
"""Apply the reviewed V1.6.1 car-barrier routing patch to an extracted source ZIP."""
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
    replace_once(app / "tools/routing_rules.py",
'''def oneway_direction(tags: dict) -> str:
''',
'''def barrier_blocks_motor_vehicle(tags: dict) -> bool:
    """Return whether an OSM barrier node must split a passenger-car route.

    Explicit motor-vehicle access overrides generic barrier defaults. Unknown
    gate-like barriers are not assumed closed; physical bollards/blocks and
    pedestrian-only barriers are conservatively treated as impassable.
    """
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
    replace_once(builder,
'''from routing_rules import access_allowed, oneway_direction, speed_kmh, EXCLUDED, compile_way_segments, compile_turn_restriction
''',
'''from routing_rules import access_allowed, oneway_direction, speed_kmh, EXCLUDED, compile_way_segments, compile_turn_restriction, barrier_blocks_motor_vehicle
''')
    replace_once(builder, '''        self.road_ways_compiled = 0
''', '''        self.road_ways_compiled = 0
        self.blocked_barrier_nodes = set()
''')
    replace_once(builder,
'''        tags = dict(n.tags)
        if not self.prepared.covers(Point(lon, lat)):
            return
''',
'''        tags = dict(n.tags)
        if not self.prepared.covers(Point(lon, lat)):
            return
        if barrier_blocks_motor_vehicle(tags):
            self.blocked_barrier_nodes.add(str(n.id))
''')
    replace_once(builder,
'''                coords.append((n.ref, n.location.lon, n.location.lat))
''',
'''                if str(n.ref) in self.blocked_barrier_nodes:
                    coords.append(None)
                else:
                    coords.append((n.ref, n.location.lon, n.location.lat))
''')
    replace_once(builder,
'''       "roadWaysCompiled":h.road_ways_compiled,
       "poiCount":len(h.pois),"addressCount":len(h.addresses),
''',
'''       "roadWaysCompiled":h.road_ways_compiled,
       "blockedBarrierNodes":len(h.blocked_barrier_nodes),
       "poiCount":len(h.pois),"addressCount":len(h.addresses),
''')
    replace_once(builder,
'''         "barrier nodes and vehicle-specific dimensions/weight limits are not yet modeled",
''',
'''         "selected physical barrier nodes are conservatively removed from car routing; complex barrier/access combinations need further validation",
         "vehicle-specific dimensions/weight limits are not yet modeled",
''')
    replace_once(builder,
'''      "roadWaysCompiled":h.road_ways_compiled,
      "warnings":graph["metadata"]["limitations"],
''',
'''      "roadWaysCompiled":h.road_ways_compiled,
      "blockedBarrierNodes":len(h.blocked_barrier_nodes),
      "warnings":graph["metadata"]["limitations"],
''')
    tests = app / "tests/routing_rules_test.py"
    replace_once(tests,
'''from routing_rules import access_allowed, oneway_direction, speed_kmh, compile_way_segments, compile_turn_restriction
''',
'''from routing_rules import access_allowed, oneway_direction, speed_kmh, compile_way_segments, compile_turn_restriction, barrier_blocks_motor_vehicle
''')
    replace_once(tests, '''    def test_speed(self):
''',
'''    def test_barrier_nodes(self):
        self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"bollard"}))
        self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"cycle_barrier"}))
        self.assertFalse(barrier_blocks_motor_vehicle({"barrier":"bollard", "motor_vehicle":"yes"}))
        self.assertFalse(barrier_blocks_motor_vehicle({"barrier":"gate"}))
        self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"gate", "motor_vehicle":"no"}))
        self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"gate", "access":"private"}))
        self.assertFalse(barrier_blocks_motor_vehicle({"highway":"traffic_signals"}))
        nodes, edges = compile_way_segments("barrier-test", {"highway":"residential"},
            [("A",139.0,35.0), None, ("C",139.02,35.0)], lambda *_: True)
        self.assertEqual(edges, [])

    def test_speed(self):
''')
    print("Applied car-barrier patch to", app)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", required=True, type=Path)
    apply(parser.parse_args().app_dir.resolve())
