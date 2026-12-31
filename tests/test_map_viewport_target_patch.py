from pathlib import Path
import hashlib
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apply_map_viewport_target_patch import patch_css, patch_dir, MARKER

PACKAGE = Path(sys.argv[1]) if len(sys.argv) > 1 else None
if len(sys.argv) > 1:
    sys.argv = sys.argv[:1]

class MapViewportTargetTests(unittest.TestCase):
    def test_portrait_target_is_scoped_and_keeps_panel_scrollable(self):
        source = """
.map-wrap { min-height: max(42dvh, 280px); }
.bottom-panel { max-height: min(36dvh, 300px); overflow-y: auto; }
@media (max-height: 520px) {
  .map-wrap { min-height: max(34dvh, 150px); }
  .bottom-panel { max-height: min(44dvh, 210px); }
}
"""
        patched = patch_css(source)
        self.assertIn(MARKER, patched)
        self.assertIn("@media (max-width: 699px) and (min-height: 521px)", patched)
        self.assertIn("min-height: max(58dvh, 400px)", patched)
        self.assertIn("max-height: min(22dvh, 185px)", patched)
        self.assertIn("overflow-y: auto", patched)
        self.assertIn("overscroll-behavior: contain", patched)
        self.assertIn("min-height: 36px", patched)
        self.assertIn("min-height: 32px", patched)
        # The original compact-landscape rules remain intact and are not overridden.
        self.assertIn("@media (max-height: 520px)", patched)
        self.assertIn("max-height: min(44dvh, 210px)", patched)

    def test_patch_is_idempotent(self):
        once = patch_css(".map-wrap { min-height: 1px; }")
        self.assertEqual(patch_css(once), once)

    def test_incomplete_existing_marker_fails_closed(self):
        damaged = MARKER + "\n.map-wrap { min-height: 0; }"
        with self.assertRaises(ValueError):
            patch_css(damaged)

    def test_package_patch_changes_only_css(self):
        if PACKAGE is None:
            self.skipTest("full package path not provided")
        with tempfile.TemporaryDirectory() as tmp:
            import shutil
            root = Path(tmp)
            shutil.copytree(PACKAGE, root, dirs_exist_ok=True)
            before = {
                p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in root.rglob("*") if p.is_file() and p.name != "css/navi.css"
            }
            css_path = root / "css/navi.css"
            candidate_css = css_path.read_text(encoding="utf-8")
            # The cumulative workflow applies the patch before running this test.
            # Strip only our final, uniquely marked block in the temporary copy so
            # the test always exercises a real first application without changing
            # the actual package under test.
            if MARKER in candidate_css:
                candidate_css = candidate_css.split(MARKER, 1)[0].rstrip() + "\n"
                css_path.write_text(candidate_css, encoding="utf-8")
            css_before = css_path.read_text(encoding="utf-8")
            self.assertTrue(patch_dir(root))
            css_once = css_path.read_text(encoding="utf-8")
            self.assertNotEqual(css_before, css_once)
            self.assertFalse(patch_dir(root))
            self.assertEqual(css_path.read_text(encoding="utf-8"), css_once)
            after = {
                p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in root.rglob("*") if p.is_file() and p.name != "css/navi.css"
            }
            self.assertEqual(before, after)

if __name__ == "__main__":
    unittest.main(verbosity=2)
