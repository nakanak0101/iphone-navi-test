#!/usr/bin/env python3
"""Validate the reconstructed Run #153 rural-POI sensitivity fixture."""
from __future__ import annotations

import csv
import math
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "run153-rural-poi-181.csv"


class Run153RuralPoiManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with FIXTURE.open(encoding="utf-8", newline="") as stream:
            cls.rows = list(csv.DictReader(stream))

    def test_exact_reconstructed_sample_size_and_category_counts(self):
        self.assertEqual(len(self.rows), 181)
        counts = Counter(row["category"] for row in self.rows)
        self.assertEqual(counts, {"camp_site": 47, "viewpoint": 57, "farm": 77})

    def test_stable_poi_ids_are_unique_and_populated(self):
        ids = [row["poi_id"] for row in self.rows]
        self.assertEqual(len(set(ids)), 181)
        self.assertTrue(all(ids))

    def test_each_record_matches_the_documented_80m_snap_gate(self):
        for row in self.rows:
            with self.subTest(poi_id=row["poi_id"]):
                lon = float(row["lon"])
                lat = float(row["lat"])
                distance = float(row["nearest_graph_node_distance_m"])
                self.assertTrue(math.isfinite(lon) and -180 <= lon <= 180)
                self.assertTrue(math.isfinite(lat) and -90 <= lat <= 90)
                self.assertTrue(row["nearest_graph_node_id"])
                self.assertTrue(math.isfinite(distance))
                self.assertGreaterEqual(distance, 0)
                self.assertLessEqual(distance, 80.0)

    def test_documented_representative_snaps_are_reproduced(self):
        by_id = {row["poi_id"]: row for row in self.rows}
        self.assertAlmostEqual(float(by_id["3309473982"]["nearest_graph_node_distance_m"]), 9.914, places=3)
        self.assertAlmostEqual(float(by_id["4843788521"]["nearest_graph_node_distance_m"]), 21.919, places=3)
        self.assertAlmostEqual(float(by_id["4844742222"]["nearest_graph_node_distance_m"]), 15.063, places=3)
        self.assertAlmostEqual(float(by_id["4973487698"]["nearest_graph_node_distance_m"]), 19.557, places=3)
        self.assertAlmostEqual(float(by_id["9365280921"]["nearest_graph_node_distance_m"]), 29.230, places=3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
