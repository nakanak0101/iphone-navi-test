import importlib.util
import json
import math
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("tiled_graph_partition", ROOT / "tools/tiled_graph_partition_prototype.py")
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)

RAW = {
    "region": "tile-test",
    "nodes": [
        {"id": "100", "lon": -135.1, "lat": 10.0},
        {"id": "200", "lon": -44.9, "lat": 10.0},
        {"id": "300", "lon": 45.1, "lat": 10.0},
        {"id": "400", "lon": 135.1, "lat": 10.0}
    ],
    "edges": [
        {"from": "100", "to": "200", "wayId": "a", "lengthM": 100, "speedKmh": 40,
         "shape": [[-135.1,10],[-100,10],[-50,10],[-44.9,10]]},
        {"from": "200", "to": "300", "wayId": "b", "lengthM": 100, "speedKmh": 30,
         "shape": [[-44.9,10],[0,10],[45.1,10]]},
        {"from": "300", "to": "400", "wayId": "c", "lengthM": 100, "speedKmh": 50,
         "shape": [[45.1,10],[90,10],[135.1,10]]},
        {"from": "400", "to": "300", "wayId": "c", "lengthM": 100, "speedKmh": 50,
         "shape": [[135.1,10],[90,10],[45.1,10]]}
    ],
    "turnRestrictions": [
        {"viaNode": "200", "fromWay": "a", "toWay": "b", "kind": "no", "restriction": "no_straight_on"}
    ]
}

class TiledGraphPartitionPrototypeTests(unittest.TestCase):
    def test_nodes_owned_once_and_directed_edges_conserved(self):
        result = module.build_partition(RAW, zoom=3)
        nodes = [node["nodeId"] for tile in result["tiles"].values() for node in tile["nodes"]]
        edges = [edge["edgeId"] for tile in result["tiles"].values() for edge in tile["edges"]]
        self.assertEqual(sorted(nodes), [0,1,2,3])
        self.assertEqual(len(nodes), len(set(nodes)))
        self.assertEqual(sorted(edges), [0,1,2,3])
        self.assertEqual(len(edges), len(set(edges)))
        # No reverse direction is synthesized: edge count remains the 4 source directed edges.
        self.assertEqual(result["directedEdgeCount"], len(RAW["edges"]))

    def test_cross_tile_portals_and_boundary_turn_restriction_are_retained(self):
        result = module.build_partition(RAW, zoom=3)
        self.assertGreater(result["portalCount"], 0)
        restriction_tiles = [tile for tile in result["tiles"].values() if tile["turnRestrictions"]]
        self.assertEqual(len(restriction_tiles), 1)
        restriction = restriction_tiles[0]["turnRestrictions"][0]
        via_tile = module.tile_id(-44.9, 10.0, 3)
        self.assertEqual(restriction_tiles[0]["id"], via_tile)
        self.assertEqual(restriction["kind"], "no")
        portal = next(p for p in result["portalIndex"] if p["edgeId"] == 1)
        self.assertEqual(portal["fromNode"], 1)
        self.assertEqual(portal["toNode"], 2)
        self.assertNotEqual(portal["fromTile"], portal["toTile"])

    def test_long_edge_geometry_has_spatial_references_without_duplicating_route_edge(self):
        result = module.build_partition(RAW, zoom=3)
        edge = result["edgeLedger"][0]
        self.assertGreater(len(edge["spatialTiles"]), 2)
        edge_locations = [
            item["edgeId"]
            for tile in result["tiles"].values()
            for item in tile["edges"]
            if item["edgeId"] == 0
        ]
        self.assertEqual(edge_locations, [0])
        for tile_id in edge["spatialTiles"]:
            self.assertIn(0, result["spatialEdgeIndex"][tile_id])


    def _lonlat_from_tile_xy(self, x, y, zoom):
        n = 1 << zoom
        lon = x / n * 360.0 - 180.0
        mercator = math.pi * (1.0 - 2.0 * y / n)
        lat = math.degrees(math.atan(math.sinh(mercator)))
        return [lon, lat]

    def test_vertical_boundary_segment_covers_both_adjacent_columns(self):
        zoom = 2
        a = self._lonlat_from_tile_xy(1.0, 0.25, zoom)
        b = self._lonlat_from_tile_xy(1.0, 1.75, zoom)
        result = set(module.sampled_shape_tiles([a, b], zoom))
        self.assertEqual(result, {
            "2/0/0", "2/1/0", "2/0/1", "2/1/1"
        })

    def test_horizontal_boundary_segment_covers_both_adjacent_rows(self):
        zoom = 2
        a = self._lonlat_from_tile_xy(0.25, 1.0, zoom)
        b = self._lonlat_from_tile_xy(2.25, 1.0, zoom)
        result = set(module.sampled_shape_tiles([a, b], zoom))
        self.assertEqual(result, {
            "2/0/0", "2/0/1", "2/1/0", "2/1/1", "2/2/0", "2/2/1"
        })

    def test_corner_touch_includes_all_four_closed_cells(self):
        zoom = 2
        a = self._lonlat_from_tile_xy(0.5, 0.5, zoom)
        b = self._lonlat_from_tile_xy(1.5, 1.5, zoom)
        result = set(module.sampled_shape_tiles([a, b], zoom))
        self.assertEqual(result, {"2/0/0", "2/1/0", "2/0/1", "2/1/1"})

    def test_antimeridian_segment_uses_wrapped_short_path(self):
        result = set(module.sampled_shape_tiles([[179.0, 0.0], [-179.0, 0.0]], 2))
        self.assertEqual(result, {"2/3/1", "2/0/1", "2/3/2", "2/0/2"})

    def test_dense_reference_samples_have_no_missing_spatial_cells(self):
        import random
        randomizer = random.Random(20261229)
        zoom = 5
        for _ in range(80):
            x0 = randomizer.uniform(0.0, 1 << zoom)
            x1 = randomizer.uniform(0.0, 1 << zoom)
            y0 = randomizer.uniform(0.01, (1 << zoom) - 0.01)
            y1 = randomizer.uniform(0.01, (1 << zoom) - 0.01)
            # Avoid a world-spanning edge: shortest x wrap is used by production helper.
            if abs(x1 - x0) > (1 << zoom) / 2:
                continue
            a = self._lonlat_from_tile_xy(x0, y0, zoom)
            b = self._lonlat_from_tile_xy(x1, y1, zoom)
            covered = set(module.sampled_shape_tiles([a, b], zoom))
            for step in range(1001):
                t = step / 1000
                x = x0 + (x1 - x0) * t
                y = y0 + (y1 - y0) * t
                touched = module._cells_touching_point(x, y, zoom)
                self.assertTrue(touched.issubset(covered),
                    f"sampled reference point uncovered: {touched - covered}")

    def test_spatial_index_missing_reference_fails_validation(self):
        result = module.build_partition(RAW, zoom=3)
        key = next(iter(result["spatialEdgeIndex"]))
        result["spatialEdgeIndex"][key] = result["spatialEdgeIndex"][key][1:]
        with self.assertRaisesRegex(ValueError, "incomplete"):
            module.validate_partition(result, RAW)

    def test_portal_missing_or_wrong_edge_fails_validation(self):
        result = module.build_partition(RAW, zoom=3)
        result["portalIndex"].pop()
        with self.assertRaisesRegex(ValueError, "portal index"):
            module.validate_partition(result, RAW)

    def test_segment_coverage_limit_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "coverage limit"):
            module._segment_supercover_tiles([-170.0, 0.0], [170.0, 0.0], 20, max_cells=10)

    def test_partition_is_deterministic(self):
        a = module.build_partition(RAW, zoom=3)
        b = module.build_partition(RAW, zoom=3)
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))

    def test_missing_edge_endpoint_fails_closed(self):
        bad = json.loads(json.dumps(RAW))
        bad["edges"][0]["to"] = "missing"
        with self.assertRaisesRegex(ValueError, "endpoint missing"):
            module.build_partition(bad, zoom=3)

    def test_unknown_turn_way_fails_closed(self):
        bad = json.loads(json.dumps(RAW))
        bad["turnRestrictions"][0]["toWay"] = "unseen-way"
        with self.assertRaisesRegex(ValueError, "way missing"):
            module.build_partition(bad, zoom=3)

    def test_unresolved_via_node_fails_closed(self):
        bad = json.loads(json.dumps(RAW))
        bad["turnRestrictions"][0]["viaNode"] = "missing"
        with self.assertRaisesRegex(ValueError, "via node missing"):
            module.build_partition(bad, zoom=3)

    def test_manifest_and_tile_files_are_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "input.json"
            output = Path(tmp) / "tiles"
            source.write_text(json.dumps(RAW))
            manifest = module.partition_file(source, output, 3)
            self.assertEqual(manifest["directedEdgeCount"], len(RAW["edges"]))
            self.assertEqual(manifest["portalCount"], len(module.build_partition(RAW,3)["portalIndex"]))
            self.assertTrue((output / "manifest.json").is_file())
            self.assertEqual(len(list(output.glob("*.json"))), manifest["tileCount"] + 1)

if __name__ == "__main__":
    unittest.main(verbosity=2)
