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


def insert_after_super(constructor: str, statement: str) -> str:
    """Insert an indented statement after super().__init__(), handling semicolon-packed lines."""
    if statement in constructor:
        return constructor
    lines = constructor.splitlines()
    matches = [i for i, line in enumerate(lines) if "super().__init__()" in line]
    if len(matches) != 1:
        raise SystemExit(f"Expected one super().__init__() anchor, found {len(matches)}")
    index = matches[0]
    line = lines[index]
    indent = line[:len(line) - len(line.lstrip())]
    before, suffix = line.split("super().__init__()", 1)
    suffix = suffix.strip()
    if suffix.startswith(";"):
        suffix = suffix[1:].strip()
    lines[index] = before + "super().__init__()"
    lines.insert(index + 1, indent + statement)
    if suffix:
        lines.insert(index + 2, indent + suffix)
    return "\n".join(lines) + ("\n" if constructor.endswith("\n") else "")


def apply(app: Path) -> None:
    rules = app / "tools/routing_rules.py"
    text = rules.read_text(encoding="utf-8")
    helper_definition = '''def barrier_blocks_motor_vehicle(tags: dict) -> bool:
    """Return True when a barrier should be excluded from ordinary car routing.

    OSM access specificity is resolved from the most specific car mode to the
    generic parent: motorcar > motor_vehicle > vehicle > access. Conditional
    access is excluded because this offline builder has no time-aware evaluator.
    Destination/customer/delivery/permit-only values are not treated as generally
    routable: the router cannot prove that the journey qualifies for them.
    Undocumented barrier defaults fail closed, except documented vehicle-passable
    cases (entrance, cattle_grid and toll_booth).
    """
    barrier = str(tags.get("barrier", "")).strip().lower()
    if not barrier:
        return False

    conditional_keys = (
        "access:conditional", "vehicle:conditional",
        "motor_vehicle:conditional", "motorcar:conditional",
    )
    if any(str(tags.get(key, "")).strip() for key in conditional_keys):
        return True

    routable_access = {"yes", "permissive"}
    for key in ("motorcar", "motor_vehicle", "vehicle", "access"):
        value = str(tags.get(key, "")).strip().lower()
        if value:
            # "designated" is meaningful for a specific transport mode, but
            # access=designated is explicitly not a meaningful generic value.
            allowed = routable_access | ({"designated"} if key != "access" else set())
            return value not in allowed

    return barrier not in {"entrance", "cattle_grid", "toll_booth"}


'''
    helper_start = text.find("def barrier_blocks_motor_vehicle")
    helper_end = text.find("\ndef oneway_direction(tags: dict) -> str:", helper_start)
    if helper_start < 0:
        replace_once(rules, "def oneway_direction(tags: dict) -> str:\n",
                     helper_definition + "def oneway_direction(tags: dict) -> str:\n")
    elif helper_end < 0:
        raise SystemExit("Could not locate end of existing barrier helper")
    else:
        text = text[:helper_start] + helper_definition + text[helper_end + 1:]
        rules.write_text(text, encoding="utf-8")

    builder = app / "tools/build_region.py"
    source = builder.read_text(encoding="utf-8")
    import_lines = [line for line in source.splitlines() if line.startswith("from routing_rules import ")]
    if not import_lines:
        raise SystemExit("routing_rules import line not found")
    if "barrier_blocks_motor_vehicle" not in import_lines[0]:
        # Patch the actual import statement, not an expected spelling of it.
        old_line = import_lines[0]
        replace_once(builder, old_line, old_line.rstrip() + ", barrier_blocks_motor_vehicle")
        source = builder.read_text(encoding="utf-8")

    # Initialize the set in Collector.__init__; do not use a global substring
    # test because references in node()/way() do not imply initialization.
    if "class Collector" not in source:
        raise SystemExit("Collector class not found")
    init_statement = "self.blocked_barrier_nodes=set()"
    constructor_start = source.index("class Collector")
    constructor_end = source.index("    def node", constructor_start)
    constructor = source[constructor_start:constructor_end]
    if init_statement not in constructor:
        # The exact old source has a compressed one-line constructor; avoid
        # appending to an assumed anchor and insert a dedicated statement.
        init_call = "super().__init__()"
        if init_call not in constructor:
            raise SystemExit("Collector.__init__ base initialization anchor not found")
        updated_constructor = insert_after_super(constructor, init_statement)
        source = source[:constructor_start] + updated_constructor + source[constructor_end:]
        builder.write_text(source, encoding="utf-8")
    source = builder.read_text(encoding="utf-8")
    constructor_start = source.index("class Collector")
    constructor_end = source.index("    def node", constructor_start)
    constructor = source[constructor_start:constructor_end]
    if init_statement not in constructor:
        raise SystemExit("blocked_barrier_nodes initialization did not land inside Collector.__init__")

    # Refresh the archive's routing-rule tests. Read the file before any access;
    # the previous patch referenced test_source before initialization and failed
    # on a clean V1.6.1 archive.
    tests = app / "tests/routing_rules_test.py"
    test_source = tests.read_text(encoding="utf-8")
    test_import = "from routing_rules import access_allowed, oneway_direction, speed_kmh, compile_way_segments, compile_turn_restriction"
    test_import_lines = [line for line in test_source.splitlines()
                         if line.startswith(test_import)]
    if test_import_lines and "barrier_blocks_motor_vehicle" not in test_import_lines[0]:
        test_source = test_source.replace(test_import_lines[0],
                                          test_import_lines[0] + ", barrier_blocks_motor_vehicle", 1)
    test_source = test_source.replace(
        'self.assertFalse(barrier_blocks_motor_vehicle({"barrier":"gate"}))',
        'self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"gate"}))')
    if 'self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"gate"}))' not in test_source:
        anchor = "    def test_speed(self):"
        cases = '''    def test_barrier_semantics_extended(self):
        self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"gate"}))
        self.assertFalse(barrier_blocks_motor_vehicle({"barrier":"entrance"}))
        self.assertFalse(barrier_blocks_motor_vehicle({"barrier":"cattle_grid"}))
        self.assertFalse(barrier_blocks_motor_vehicle({"barrier":"toll_booth"}))
        self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"unknown_barrier"}))
        self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"gate", "access:conditional":"no @ (Mo-Fr)"}))
        self.assertFalse(barrier_blocks_motor_vehicle({"barrier":"gate", "motorcar":"yes", "motor_vehicle":"no"}))

'''
        if anchor not in test_source:
            raise SystemExit("Extended barrier test insertion anchor not found")
        test_source = test_source.replace(anchor, cases + anchor, 1)
    tests.write_text(test_source, encoding="utf-8")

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

    # The older limitation text became stale once barrier nodes were split out
    # of the motor-vehicle routing graph. Keep the generated build report honest.
    stale_barrier_warning = "barrier nodes and vehicle-specific dimensions/weight limits are not yet modeled"
    accurate_barrier_warning = "barrier nodes that block ordinary motor vehicles are excluded from the routing graph; vehicle-specific dimensions/weight limits are not modeled"
    # The limitation list exists only in the real app archive, not in minimal
    # patcher fixtures. Update it when present; do not fail a fixture that
    # intentionally omits build-report metadata.
    if stale_barrier_warning in source:
        source = source.replace(stale_barrier_warning, accurate_barrier_warning, 1)
        builder.write_text(source, encoding="utf-8")
        source = builder.read_text(encoding="utf-8")
    if stale_barrier_warning in source:
        raise SystemExit("Stale barrier limitation warning remains in build_region.py")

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

    # Increase retry tolerance for temporary Geofabrik connection failures.
    # Keep the official host: alternate legacy mirrors may serve stale extracts.
    build_script = app / "tools/build_chiba.sh"
    build_text = build_script.read_text(encoding="utf-8")
    download_replacements = (
        ('curl -fL --retry 3 --retry-all-errors "$PBF_MD5_URL" -o "$PBF.md5"',
         'curl -fL --connect-timeout 30 --max-time 1800 --retry 8 --retry-all-errors --retry-max-time 600 "$PBF_MD5_URL" -o "$PBF.md5"'),
        ('EXPECTED="$(awk \'{print $1}\' "$PBF.md5")"',
         'EXPECTED="$(awk \'NF {print $1; exit}\' "$PBF.md5")"\n[[ "$EXPECTED" =~ ^[[:xdigit:]]{32}$ ]] || { echo "Invalid Geofabrik MD5 sidecar"; rm -f "$PBF.md5"; exit 2; }'),
        ('curl -fL --retry 3 --retry-all-errors -C - "$PBF_URL" -o "$PART"',
         'curl -fL --connect-timeout 30 --max-time 1800 --retry 8 --retry-all-errors --retry-max-time 600 -C - "$PBF_URL" -o "$PART"'),
    )
    for old, new in download_replacements:
        if new in build_text:
            continue
        if old not in build_text:
            raise SystemExit("Geofabrik download anchor not found in build_chiba.sh: " + old)
        build_text = build_text.replace(old, new, 1)
    build_script.write_text(build_text, encoding="utf-8")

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
        self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"gate"}))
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

    # Refresh legacy tests that already had an older barrier helper test block.
    test_source = test_source.replace(
        'self.assertFalse(barrier_blocks_motor_vehicle({"barrier":"gate"}))',
        'self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"gate"}))')
    if '"access:conditional"' not in test_source:
        extra_cases = '''        self.assertFalse(barrier_blocks_motor_vehicle({"barrier":"entrance"}))
        self.assertFalse(barrier_blocks_motor_vehicle({"barrier":"cattle_grid"}))
        self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"gate", "access:conditional":"no @ (Mo-Fr)" }))
        self.assertFalse(barrier_blocks_motor_vehicle({"barrier":"gate", "motorcar":"yes", "motor_vehicle":"no"}))
        self.assertTrue(barrier_blocks_motor_vehicle({"barrier":"unknown_barrier"}))
'''
        test_anchor = "    def test_speed(self):"
        if test_anchor not in test_source:
            raise SystemExit("Barrier regression test insertion anchor not found")
        test_source = test_source.replace(test_anchor, extra_cases + test_anchor, 1)
    tests.write_text(test_source, encoding="utf-8")

    # Fail closed if a malformed/unsorted PBF delivers a node after the first way.
    # Standard sorted extracts deliver all nodes before ways; this also protects
    # the locations index and ensures the barrier-node set is complete.
    if "self.seen_way=False" not in source:
        constructor_start = source.index("class Collector")
        constructor_end = source.index("    def node", constructor_start)
        constructor = source[constructor_start:constructor_end]
        constructor_anchor = "super().__init__()"
        if constructor_anchor not in constructor:
            raise SystemExit("Collector base initialization not found for PBF order guard")
        updated = insert_after_super(constructor, "self.seen_way=False")
        source = source[:constructor_start] + updated + source[constructor_end:]
        builder.write_text(source, encoding="utf-8")
    source = builder.read_text(encoding="utf-8")
    node_method_anchor = "    def node(self,n):\n"
    node_guard = "    def node(self,n):\n        if self.seen_way:\n            raise RuntimeError('Unsorted OSM PBF: node callback received after way callback; refusing incomplete barrier graph')\n"
    if node_guard not in source:
        if source.count(node_method_anchor) != 1:
            raise SystemExit("Collector node callback anchor is ambiguous")
        source = source.replace(node_method_anchor, node_guard, 1)
    way_method_anchor = "    def way(self,w):\n"
    way_guard = "    def way(self,w):\n        self.seen_way=True\n"
    if way_guard not in source:
        if source.count(way_method_anchor) != 1:
            raise SystemExit("Collector way callback anchor is ambiguous")
        source = source.replace(way_method_anchor, way_guard, 1)
    builder.write_text(source, encoding="utf-8")

    # Ensure the generated download script remains syntactically valid shell.
    import subprocess
    subprocess.run(["bash", "-n", str(build_script)], check=True)
    if "barrier_blocks_motor_vehicle" not in [line for line in builder.read_text(encoding="utf-8").splitlines()
                                               if line.startswith("from routing_rules import ")][0]:
        raise SystemExit("barrier helper import verification failed")
    print("Applied V1.6.2 car-barrier routing and resilient download patch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", required=True, type=Path)
    apply(parser.parse_args().app_dir.resolve())
