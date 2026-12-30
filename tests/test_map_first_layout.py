from pathlib import Path
import hashlib
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apply_map_first_layout import patch_css, patch_html, patch_dir, REQUIRED_IDS, element_ids

PACKAGE = Path(sys.argv[1]) if len(sys.argv) > 1 else None
if len(sys.argv) > 1:
    sys.argv = sys.argv[:1]

class MapFirstLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if PACKAGE is None:
            raise RuntimeError("package directory argument is required")
        cls.html = (PACKAGE / "index.html").read_text(encoding="utf-8")
        cls.css = (PACKAGE / "css/navi.css").read_text(encoding="utf-8")

    def test_map_area_gets_more_space_and_panel_can_scroll(self):
        css = patch_css(self.css)
        self.assertIn("min-height: max(42dvh, 280px)", css)
        self.assertIn("max-height: min(36dvh, 300px)", css)
        self.assertIn("overflow-y: auto", css)
        self.assertIn("overscroll-behavior: contain", css)
        self.assertIn("@media (max-height: 520px)", css)

    def test_safe_mode_message_is_collapsible_but_retry_remains_available(self):
        html = patch_html(self.html)
        self.assertIn('<details class="safe-mode-details">', html)
        self.assertIn("<summary>道路データ Safe Mode · 詳細</summary>", html)
        self.assertIn('id="graphBootSafeMessage"', html)
        self.assertIn('id="retryGraphBoot"', html)
        self.assertIn('id="graphBootSafeNotice" hidden', html)

    def test_all_navigation_control_ids_are_preserved(self):
        before = element_ids(self.html)
        after = element_ids(patch_html(self.html))
        self.assertEqual(before, after)
        self.assertTrue(REQUIRED_IDS.issubset(after))

    def test_unknown_or_partial_html_patch_fails_closed(self):
        partial = self.html.replace(
            'class="data-manager" id="graphBootSafeNotice"',
            'class="data-manager safe-mode-notice" id="graphBootSafeNotice"'
        )
        with self.assertRaises(ValueError):
            patch_html(partial)

    def test_css_patch_is_idempotent_and_partial_patch_is_rejected(self):
        patched = patch_css(self.css)
        self.assertEqual(patch_css(patched), patched)
        damaged = patched.replace("max-height: min(36dvh, 300px)", "max-height: 0")
        with self.assertRaises(ValueError):
            patch_css(damaged)

    def test_full_candidate_changes_only_html_and_css(self):
        with tempfile.TemporaryDirectory() as tmp:
            import shutil
            root = Path(tmp)
            shutil.copytree(PACKAGE, root, dirs_exist_ok=True)
            runtime_before = {
                path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in (root / "js").rglob("*") if path.is_file()
            }
            patch_dir(root)
            runtime_after = {
                path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in (root / "js").rglob("*") if path.is_file()
            }
            self.assertEqual(runtime_before, runtime_after)
            self.assertNotEqual(self.css, (root / "css/navi.css").read_text(encoding="utf-8"))
            self.assertNotEqual(self.html, (root / "index.html").read_text(encoding="utf-8"))

if __name__ == "__main__":
    unittest.main(verbosity=2)
