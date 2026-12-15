#!/usr/bin/env python3
"""Exercise the V1.6.2 patcher against clean legacy-source fixtures.

This does not replace the workflow's test against the official V1.6.1 ZIP.
It checks patcher anchors, syntax, and repeat-application stability without
network access or heavyweight OSM dependencies.
"""
from __future__ import annotations

import ast
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path


RULES = '''"""Fixture routing rules."""
ALLOWED = {"yes", "permissive", "designated", "destination", "delivery", "customers"}

def oneway_direction(tags: dict) -> str:
    return "both"
'''

BUILDER = """from routing_rules import access_allowed, oneway_direction, speed_kmh, EXCLUDED, compile_way_segments, compile_turn_restriction
class Collector:
    def __init__(self,poly):
        super().__init__();self.poly=poly;self.bounds=poly.bounds;self.ways=[];self.pois=[];self.addresses=[]
    def node(self,n):
        if not n.location.valid():return
        lon,lat=n.location.lon,n.location.lat
        tags=dict(n.tags)
        if self.poly.covers(Point(lon,lat)):
            category=(tags.get("amenity") or "")
    def way(self,w):
        pass
def compile_graph(h, poly):
    graph_nodes={};edges=[]
    for way_id,tags,coords in h.ways:
        way_nodes,way_edges=compile_way_segments(
            way_id,tags,coords,lambda lon,lat: poly.covers(Point(lon,lat)))
        graph_nodes.update(way_nodes)
        edges.extend(way_edges)
"""

LEGACY_ROUTING_TEST = """from routing_rules import access_allowed, oneway_direction, speed_kmh, compile_way_segments, compile_turn_restriction
class RoutingRuleTests:
    def test_speed(self):
        pass
"""

BUILD_SCRIPT = """#!/usr/bin/env bash
set -euo pipefail
PBF_MD5_URL="https://example.invalid/test.pbf.md5"
PBF_URL="https://example.invalid/test.pbf"
PBF="/tmp/test.pbf"
curl -fL --retry 3 --retry-all-errors "$PBF_MD5_URL" -o "$PBF.md5"
EXPECTED="$(awk '{print $1}' "$PBF.md5")"
ACTUAL=""
if [[ -s "$PBF" ]]; then ACTUAL="$(md5sum "$PBF" | awk '{print $1}')"; fi
if [[ "$EXPECTED" != "$ACTUAL" ]]; then
  PART="$PBF.part"
  curl -fL --retry 3 --retry-all-errors -C - "$PBF_URL" -o "$PART"
fi
"""


def digest_tree(app: Path) -> str:
    rels = (
        "tools/build_region.py",
        "tools/routing_rules.py",
        "tools/build_chiba.sh",
        "tests/routing_rules_test.py",
    )
    h = hashlib.sha256()
    for rel in rels:
        data = (app / rel).read_bytes()
        h.update(rel.encode("utf-8"))
        h.update(b"\0")
        h.update(hashlib.sha256(data).digest())
    return h.hexdigest()


def run_patcher(patcher: Path, app: Path) -> None:
    result = subprocess.run(
        [sys.executable, str(patcher), "--app-dir", str(app)],
        check=False,
        text=True,
        capture_output=True,
    )
    if result.returncode != 0:
        raise AssertionError(
            "patcher failed for fixture "
            f"{app.name} (exit {result.returncode})\\n"
            f"stdout:\\n{result.stdout}\\n"
            f"stderr:\\n{result.stderr}"
        )


def make_fixture(root: Path, legacy_helper: bool) -> Path:
    app = root / ("legacy-helper" if legacy_helper else "clean-v161")
    (app / "tools").mkdir(parents=True)
    (app / "tests").mkdir()
    rules = RULES
    if legacy_helper:
        rules = rules.replace(
            "def oneway_direction(tags: dict) -> str:",
            "def barrier_blocks_motor_vehicle(tags: dict) -> bool:\n    return False\n\n"
            "def oneway_direction(tags: dict) -> str:",
            1,
        )
    (app / "tools/routing_rules.py").write_text(rules, encoding="utf-8")
    (app / "tools/build_region.py").write_text(BUILDER, encoding="utf-8")
    (app / "tools/build_chiba.sh").write_text(BUILD_SCRIPT, encoding="utf-8")
    (app / "tests/routing_rules_test.py").write_text(LEGACY_ROUTING_TEST, encoding="utf-8")
    return app


def test_fixture(patcher: Path, app: Path) -> None:
    run_patcher(patcher, app)
    first = digest_tree(app)
    run_patcher(patcher, app)
    second = digest_tree(app)
    assert first == second, f"patcher is not idempotent: {first} != {second}"

    builder = (app / "tools/build_region.py").read_text(encoding="utf-8")
    rules = (app / "tools/routing_rules.py").read_text(encoding="utf-8")
    tests = (app / "tests/routing_rules_test.py").read_text(encoding="utf-8")
    assert builder.count("barrier_blocks_motor_vehicle") == 2, (
        "expected one import and one node-callback reference"
    )
    assert builder.count("self.blocked_barrier_nodes=set()") == 1
    assert builder.count("self.blocked_barrier_nodes.add(str(n.id))") == 1
    assert builder.count("routing_coords =") == 1
    assert rules.count("def barrier_blocks_motor_vehicle(") == 1
    assert tests.count("def test_barrier_semantics_extended(") == 1
    assert "access:conditional" in tests

    for path in (
        app / "tools/build_region.py",
        app / "tools/routing_rules.py",
        app / "tests/routing_rules_test.py",
    ):
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    subprocess.run(["bash", "-n", str(app / "tools/build_chiba.sh")], check=True)


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: test_barrier_patcher.py <apply_routing_barrier_patch.py>")
    patcher = Path(sys.argv[1]).resolve()
    if not patcher.is_file():
        raise SystemExit(f"patcher not found: {patcher}")
    with tempfile.TemporaryDirectory(prefix="barrier-patcher-test-") as tmp:
        root = Path(tmp)
        test_fixture(patcher, make_fixture(root, legacy_helper=False))
        test_fixture(patcher, make_fixture(root, legacy_helper=True))
    print("PASS: patcher clean/legacy fixtures, syntax, duplicate guards, and SHA256 idempotence")


if __name__ == "__main__":
    main()
