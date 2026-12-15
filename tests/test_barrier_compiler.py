#!/usr/bin/env python3
"""Integration regression tests for the V1.6.2 barrier-patched OSM Collector.

Run after apply_routing_barrier_patch.py:
    python tests/test_barrier_compiler.py <extracted-app-dir>
"""
from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

from shapely.geometry import box


def load_collector(app_dir: Path):
    tools = app_dir / "tools"
    builder = tools / "build_region.py"
    if not builder.is_file():
        raise AssertionError(f"build_region.py not found: {builder}")

    # The real builder only needs osmium.SimpleHandler as its base class while
    # these callback tests use small deterministic objects instead of a PBF.
    fake_osmium = types.ModuleType("osmium")

    class SimpleHandler:
        def __init__(self):
            pass

    fake_osmium.SimpleHandler = SimpleHandler
    sys.modules["osmium"] = fake_osmium
    sys.path.insert(0, str(tools))

    spec = importlib.util.spec_from_file_location("barrier_test_build_region", builder)
    if spec is None or spec.loader is None:
        raise AssertionError("Could not load build_region.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Location:
    def __init__(self, lon: float, lat: float, valid: bool = True):
        self.lon = lon
        self.lat = lat
        self._valid = valid

    def valid(self):
        return self._valid


class Node:
    def __init__(self, node_id: int, lon: float, lat: float, tags=()):
        self.id = node_id
        self.location = Location(lon, lat)
        self.tags = list(tags)


class WayNode:
    def __init__(self, ref: int, lon: float, lat: float):
        self.ref = ref
        self.location = Location(lon, lat)


class Way:
    def __init__(self, way_id: int, nodes, tags=()):
        self.id = way_id
        self.nodes = list(nodes)
        self.tags = list(tags)


def check_barrier_rules(module):
    rules = module
    cases = [
        ({"barrier": "bollard"}, True, "default bollard blocks cars"),
        ({"barrier": "block"}, True, "default block blocks cars"),
        ({"barrier": "lift_gate"}, True, "lift gate default is restricted"),
        ({"barrier": "swing_gate"}, True, "swing gate default is restricted"),
        ({"barrier": "gate", "access": "permissive"}, False, "explicit permissive access allows"),
        ({"barrier": "gate", "access": "designated"}, True, "generic access=designated is not meaningful"),
        ({"barrier": "gate", "motor_vehicle": "designated"}, False,
         "mode-specific motor_vehicle=designated allows"),
        ({"barrier": "bollard", "motor_vehicle": "yes"}, False, "explicit motor_vehicle=yes allows"),
        ({"barrier": "gate", "access": "private"}, True, "generic private access blocks"),
        ({"barrier": "gate", "motorcar": "no"}, True, "motorcar=no blocks"),
        ({"barrier": "gate"}, True, "unqualified gate fails closed"),
        ({"barrier": "entrance"}, False, "entrance implies access=yes"),
        ({"barrier": "cattle_grid"}, False, "cattle grid admits wheeled vehicles"),
        ({"barrier": "toll_booth"}, False, "toll booth is passable for toll-paying traffic"),
        ({"barrier": "gate", "access": "no", "vehicle": "yes"}, False,
         "vehicle=yes overrides generic access=no"),
        ({"barrier": "gate", "vehicle": "no", "motor_vehicle": "yes"}, False,
         "motor_vehicle=yes overrides vehicle=no"),
        ({"barrier": "gate", "motor_vehicle": "no", "motorcar": "yes"}, False,
         "motorcar=yes overrides motor_vehicle=no"),
        ({"barrier": "gate", "motor_vehicle": "yes", "motorcar": "no"}, True,
         "motorcar=no overrides motor_vehicle=yes"),
        ({"barrier": "gate", "access": "yes", "motor_vehicle": "no"}, True,
         "motor_vehicle=no overrides access=yes"),
        ({"barrier": "gate", "access": "destination"}, True,
         "destination-only access is not generally routable"),
        ({"barrier": "gate", "access": "customers"}, True,
         "customer-only access is not generally routable"),
        ({"barrier": "gate", "access": "delivery"}, True,
         "delivery-only access is not generally routable"),
        ({"barrier": "gate", "access": "permit"}, True,
         "permit-only access is not generally routable"),
        ({"barrier": "gate", "access": "agricultural"}, True,
         "agricultural-only access is not generally routable"),
        ({"barrier": "gate", "access": "forestry"}, True,
         "forestry-only access is not generally routable"),
        ({"barrier": "gate", "access": "military"}, True,
         "military-only access is not generally routable"),
        ({"barrier": "gate", "motorcar": "permissive"}, False,
         "motorcar=permissive allows ordinary car access"),
        ({"barrier": "gate", "vehicle": "permissive"}, False,
         "vehicle=permissive allows vehicle access"),
        ({"barrier": "gate", "motorcar": "unknown"}, True, "unknown access value fails closed"),
        ({"barrier": "gate", "access:conditional": "no @ (Mo-Fr)"}, True,
         "conditional access is conservatively blocked"),
        ({"barrier": "gate", "motor_vehicle:conditional": "no @ (Mo-Fr)"}, True,
         "vehicle conditional access is conservatively blocked"),
        ({"barrier": "unknown_barrier"}, True, "unknown barrier fails closed"),
        ({"highway": "traffic_signals"}, False, "non-barrier node is ignored"),
    ]
    for tags, expected, label in cases:
        actual = rules.barrier_blocks_motor_vehicle(tags)
        assert actual is expected, f"{label}: expected {expected}, got {actual}"


def check_collector_coordinate_preservation_and_route_split(module):
    polygon = box(139.0, 35.0, 140.0, 36.0)
    collector = module.Collector(polygon)

    # This synthetic bollard node deliberately also carries an address and POI
    # to prove the source coordinates remain indexed unchanged.
    barrier = Node(3, 139.30, 35.30, [
        ("barrier", "bollard"),
        ("amenity", "parking"),
        ("name", "Synthetic barrier test point"),
        ("addr:street", "Regression Road"),
        ("addr:housenumber", "12"),
    ])
    collector.node(barrier)

    assert "3" in collector.blocked_barrier_nodes, "barrier node id was not collected"
    assert len(collector.pois) == 1, "POI source record was unexpectedly dropped"
    assert len(collector.addresses) == 1, "address source record was unexpectedly dropped"
    poi = collector.pois[0]
    address = collector.addresses[0]
    assert (poi["lon"], poi["lat"]) == (139.30, 35.30), "POI coordinates changed"
    assert (address["lon"], address["lat"]) == (139.30, 35.30), "address coordinates changed"

    coords = [
        WayNode(1, 139.10, 35.10),
        WayNode(2, 139.20, 35.20),
        WayNode(3, 139.30, 35.30),
        WayNode(4, 139.40, 35.40),
        WayNode(5, 139.50, 35.50),
    ]
    way = Way(77, coords, [("highway", "residential")])
    collector.way(way)
    assert len(collector.ways) == 1, "road way was not retained for graph compilation"

    # The Collector stores the unmodified source geometry; only the graph
    # compiler receives a split coordinate list.
    stored_way_id, tags, stored_coords = collector.ways[0]
    assert stored_way_id == "77"
    assert str(stored_coords[2][0]) == "3", "source way coordinates were mutated"

    routing_coords = [
        None if c is not None and str(c[0]) in collector.blocked_barrier_nodes else c
        for c in stored_coords
    ]
    graph_nodes, edges = module.compile_way_segments(
        stored_way_id, tags, routing_coords,
        lambda lon, lat: polygon.covers(module.Point(lon, lat)),
    )

    assert set(graph_nodes) == {"1", "2", "4", "5"}, (
        f"expected only the two road segments either side of barrier, got {set(graph_nodes)}"
    )
    assert len(edges) == 4, f"expected two bidirectional surviving segments, got {len(edges)}"
    assert all(edge["from"] != "3" and edge["to"] != "3" for edge in edges)
    assert not any({edge["from"], edge["to"]} == {"2", "4"} for edge in edges), (
        "route graph contains an edge that jumps across the physical barrier"
    )


def check_unsorted_pbf_fails_closed(module):
    collector = module.Collector(box(139.0, 35.0, 140.0, 36.0))
    collector.way(Way(88, [
        WayNode(10, 139.10, 35.10),
        WayNode(11, 139.20, 35.20),
    ], [("highway", "residential")]))
    try:
        collector.node(Node(12, 139.30, 35.30, [("barrier", "bollard")]))
    except RuntimeError as exc:
        assert "Unsorted OSM PBF" in str(exc)
    else:
        raise AssertionError("node callback after way callback did not fail closed")


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: test_barrier_compiler.py <extracted-app-dir>")
    app_dir = Path(sys.argv[1]).resolve()
    module = load_collector(app_dir)
    builder_source = Path(module.__file__).read_text(encoding="utf-8")
    assert "barrier nodes and vehicle-specific dimensions/weight limits are not yet modeled" not in builder_source, (
        "build report still contains the stale barrier limitation warning"
    )
    assert "barrier nodes that block ordinary motor vehicles are excluded from the routing graph" in builder_source, (
        "build report does not document the implemented barrier-node behavior"
    )
    check_barrier_rules(module)
    check_collector_coordinate_preservation_and_route_split(module)
    check_unsorted_pbf_fails_closed(module)
    print("PASS: barrier defaults/overrides, POI/address coordinate preservation, "
          "routing-only split, and unsorted-PBF fail-closed behavior")


if __name__ == "__main__":
    main()
