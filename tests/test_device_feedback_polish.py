from pathlib import Path
import sys, unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from apply_device_feedback_polish import patch_adapter,patch_html,patch_css,patch_dir,MARKER
PACKAGE=Path(sys.argv[1]) if len(sys.argv)>1 else None
if len(sys.argv)>1: sys.argv=sys.argv[:1]
class DeviceFeedbackPolishTests(unittest.TestCase):
    def test_pitch_and_marker_interpolation_contract(self):
        if PACKAGE is None:self.skipTest("package not supplied")
        s=(PACKAGE/"js/maplibre-adapter.js").read_text()
        p=patch_adapter(s)
        block=p[p.index("  function setGps("):p.index("  function centerOnGps(")]
        self.assertIn("function animateGpsMarker(",p)
        self.assertIn("requestAnimationFrame(tick)",p)
        self.assertNotIn("camera.pitch =",block)
        self.assertIn("camera.bearing =",block)
        self.assertIn("meters >= 0.6 && meters <= 120",block)
    def test_notice_is_in_header_not_bottom_panel(self):
        if PACKAGE is None:self.skipTest("package not supplied")
        p=patch_html((PACKAGE/"index.html").read_text())
        n=p.index('id="graphBootSafeNotice"')
        self.assertLess(p.index('<header class="topbar">'),n)
        self.assertLess(n,p.index('id="settingsBtn"'))
        self.assertLess(n,p.index('class="bottom-panel"'))
        for ident in ("graphBootSafeNotice","graphBootSafeMessage","retryGraphBoot"):
            self.assertEqual(p.count('id="'+ident+'"'),1)
    def test_overlay_css_idempotent(self):
        p=patch_css(".topbar { display:flex; }")
        self.assertIn(MARKER,p)
        self.assertIn("position:absolute",p)
        self.assertIn("max-height:32dvh",p)
        self.assertEqual(patch_css(p),p)
    def test_patch_directory_idempotent(self):
        if PACKAGE is None:self.skipTest("package not supplied")
        import tempfile,shutil
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)/"app";shutil.copytree(PACKAGE,root)
            # Existing app already contains the patch; a second application must be a no-op.
            self.assertFalse(patch_dir(root))
            before={x.relative_to(root).as_posix():x.read_bytes() for x in root.rglob("*") if x.is_file()}
            self.assertFalse(patch_dir(root))
            after={x.relative_to(root).as_posix():x.read_bytes() for x in root.rglob("*") if x.is_file()}
            self.assertEqual(before,after)
if __name__=="__main__":unittest.main(verbosity=2)
