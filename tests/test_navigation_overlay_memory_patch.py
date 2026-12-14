#!/usr/bin/env python3
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from apply_navigation_overlay_memory_patch import (
    NEW_GRAPH, NEW_NODES, OLD_GRAPH, OLD_NODES, patch_navigation,
)


class NavigationOverlayMemoryPatchTests(unittest.TestCase):
    def test_replaces_full_map_clones_with_prototype_overlays(self):
        original = "function routeFromSnaps(){\n" + OLD_NODES + "\n" + OLD_GRAPH + "\n}"
        patched = patch_navigation(original)
        self.assertIn(NEW_NODES, patched)
        self.assertIn(NEW_GRAPH, patched)
        self.assertNotIn(OLD_NODES, patched)
        self.assertNotIn(OLD_GRAPH, patched)
        self.assertEqual(patch_navigation(patched), patched)

    def test_unknown_source_fails_closed(self):
        with self.assertRaises(ValueError):
            patch_navigation("function routeFromSnaps(){ return {}; }")


if __name__ == "__main__":
    unittest.main()
