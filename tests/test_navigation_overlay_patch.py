from __future__ import annotations
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apply_navigation_overlay_patch import patch_navigation

BASELINE = '''  function routeFromSnaps(graph, starts, goals) {
    const nodes = { ...graph.nodes }, adjacency = { ...graph.adjacency };
    nodes.__nav_start__ = { id: "__nav_start__" };
    adjacency.__nav_start__ = [];
    const overlay = { ...graph, nodes, adjacency };
    return overlay;
  }
'''


class NavigationOverlayPatchTests(unittest.TestCase):
    def test_uses_prototype_overlay_not_full_dictionary_spreads(self):
        patched = patch_navigation(BASELINE)
        self.assertIn("const nodes = Object.create(graph.nodes);", patched)
        self.assertIn("const adjacency = Object.create(graph.adjacency);", patched)
        self.assertIn("const overlay = Object.create(graph);", patched)
        self.assertNotIn("{ ...graph.nodes }", patched)
        self.assertNotIn("{ ...graph.adjacency }", patched)
        self.assertEqual(patched.count("Object.create("), 3)

    def test_patch_is_idempotent(self):
        once = patch_navigation(BASELINE)
        self.assertEqual(patch_navigation(once), once)

    def test_unknown_or_partial_navigation_fails_closed(self):
        with self.assertRaises(ValueError):
            patch_navigation(BASELINE.replace("const overlay = { ...graph, nodes, adjacency };", "const overlay = graph;"))
        partial = BASELINE.replace("const nodes = { ...graph.nodes }, adjacency = { ...graph.adjacency };",
                                   "const nodes = Object.create(graph.nodes);")
        with self.assertRaises(ValueError):
            patch_navigation(partial)


if __name__ == "__main__":
    unittest.main()
