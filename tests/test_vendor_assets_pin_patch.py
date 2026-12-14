#!/usr/bin/env python3
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from apply_vendor_assets_pin_patch import COMMIT, OLD, NEW, patch_text


class VendorAssetPinPatchTests(unittest.TestCase):
    def test_moving_upstream_branch_is_replaced_with_immutable_commit(self):
        patched = patch_text("#!/usr/bin/env bash\n" + OLD + "\n")
        self.assertIn(COMMIT, patched)
        self.assertIn("BASEMAPS_ASSETS_COMMIT", patched)
        self.assertNotIn("archive/refs/heads/main.zip", patched)
        self.assertIn("archive/${BASEMAPS_ASSETS_COMMIT}.zip", patched)
        self.assertEqual(patch_text(patched), patched)

    def test_unknown_vendor_script_fails_closed(self):
        with self.assertRaises(ValueError):
            patch_text("#!/usr/bin/env bash\nfetch assets.zip\n")


if __name__ == "__main__":
    unittest.main()
