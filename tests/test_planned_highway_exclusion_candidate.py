from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apply_planned_highway_exclusion_candidate import patch_source

FIXTURE = ROOT / "tests" / "fixtures" / "run158_routing_rules_excerpt.py"


def load_module(source: str, name: str):
    with tempfile.TemporaryDirectory() as temp_dir:
        path = Path(temp_dir) / (name + ".py")
        path.write_text(source, encoding="utf-8")
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module


def coordinates():
    return [
        ("n1", 139.0, 35.0),
        ("n2", 139.001, 35.0),
        ("n3", 139.002, 35.0),
    ]


def compile_way(module, way_id: str, highway: str):
    return module.compile_way_segments(
        way_id,
        {"highway": highway},
        coordinates(),
        lambda lon, lat: True,
    )


class PlannedHighwayExclusionCandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = FIXTURE.read_text(encoding="utf-8")
        cls.baseline = load_module(cls.source, "run158_rules_baseline")
        cls.patched_source = patch_source(cls.source)
        cls.patched = load_module(cls.patched_source, "run158_rules_planned_candidate")

    def test_fixture_is_pinned_to_run158_source_hash(self):
        self.assertIn("50313478924", self.source)
        self.assertIn(
            "57734b58c76d7df298655c2333be269c294efcc7a1af4bf06e0db5de7ccfead4",
            self.source,
        )

    def test_baseline_compiles_planned_way_with_25_kmh_fallback(self):
        _, edges = compile_way(self.baseline, "planned-1", "planned")
        self.assertEqual(len(edges), 4)
        self.assertTrue(all(edge["highway"] == "planned" for edge in edges))
        self.assertTrue(all(edge["speed"] == 25.0 for edge in edges))

    def test_candidate_excludes_planned_way_before_edge_creation(self):
        nodes, edges = compile_way(self.patched, "planned-1", "planned")
        self.assertEqual(nodes, {})
        self.assertEqual(edges, [])

    def test_proposed_remains_excluded(self):
        nodes, edges = compile_way(self.patched, "proposed-1", "proposed")
        self.assertEqual(nodes, {})
        self.assertEqual(edges, [])

    def test_service_and_residential_are_unchanged(self):
        _, service_edges = compile_way(self.patched, "service-1", "service")
        _, residential_edges = compile_way(self.patched, "residential-1", "residential")
        self.assertEqual(len(service_edges), 4)
        self.assertEqual(len(residential_edges), 4)
        self.assertTrue(all(edge["speed"] == 15.0 for edge in service_edges))
        self.assertTrue(all(edge["speed"] == 25.0 for edge in residential_edges))

    def test_candidate_keeps_track_services_and_rest_area_compiling(self):
        # The narrow planned-only candidate must not silently remove other
        # disputed classes while the real 90/181 route gate is still pending.
        for highway in ("track", "services", "rest_area"):
            with self.subTest(highway=highway):
                _, edges = compile_way(self.patched, highway + "-1", highway)
                self.assertEqual(len(edges), 4)
                self.assertTrue(all(edge["highway"] == highway for edge in edges))
                self.assertTrue(all(edge["speed"] == 25.0 for edge in edges))

    def test_candidate_changes_only_the_exclusion_membership(self):
        self.assertEqual(self.patched.SPEED, self.baseline.SPEED)
        self.assertEqual(self.patched.ALLOWED, self.baseline.ALLOWED)
        self.assertEqual(self.patched.DENIED, self.baseline.DENIED)
        self.assertEqual(self.patched.EXCLUDED, self.baseline.EXCLUDED | {"planned"})

    def test_patch_is_idempotent(self):
        self.assertEqual(patch_source(self.patched_source), self.patched_source)

    def test_unknown_or_ambiguous_source_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "exactly one EXCLUDED set"):
            patch_source('EXCLUDED = {"footway"}\nEXCLUDED = {"path"}\n')
        with self.assertRaisesRegex(ValueError, "differs from Run #158 baseline"):
            patch_source('EXCLUDED = {"footway"}\n')


if __name__ == "__main__":
    unittest.main(verbosity=2)
