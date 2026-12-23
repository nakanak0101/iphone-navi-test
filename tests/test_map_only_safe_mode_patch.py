#!/usr/bin/env python3
import importlib.util
import unittest
from pathlib import Path

MODULE = Path(__file__).parents[1] / "tools" / "apply_map_only_safe_mode_patch.py"
spec = importlib.util.spec_from_file_location("map_only_safe_mode_patch", MODULE)
patcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(patcher)

SOURCE = """let buildings3d = true;
async function loadOfflineMapOnly(region) {
  NaviMapLibre.setBuildingsEnabled(building3d);
  return true;
}
async function decodePackageJSON(blob) { return blob.text(); }
"""

class MapOnlySafeModePatchTests(unittest.TestCase):
    def test_repairs_only_the_building_identifier(self):
        updated = patcher.patch_source(SOURCE)
        self.assertIn("setBuildingsEnabled(buildings3d)", updated)
        self.assertNotIn("setBuildingsEnabled(building3d)", updated)

    def test_idempotent(self):
        once = patcher.patch_source(SOURCE)
        self.assertEqual(patcher.patch_source(once), once)

    def test_already_fixed_is_idempotent(self):
        fixed = SOURCE.replace("setBuildingsEnabled(building3d)", "setBuildingsEnabled(buildings3d)")
        self.assertEqual(patcher.patch_source(fixed), fixed)

    def test_unknown_or_ambiguous_source_fails_closed(self):
        for source in ("function loadOfflineMapOnly() {}", SOURCE + SOURCE):
            with self.assertRaises(ValueError):
                patcher.patch_source(source)

if __name__ == "__main__":
    unittest.main(verbosity=2)
