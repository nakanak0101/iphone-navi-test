from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from apply_safe_mode_gps_camera_follow import patch_app,patch_adapter,patch_diagnostics

PACKAGE=Path(sys.argv[1]) if len(sys.argv)>1 else None
if len(sys.argv)>1:sys.argv=sys.argv[:1]

class SafeModeGpsCameraFollowPatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if PACKAGE is None:raise RuntimeError("package directory argument is required")
        cls.app=(PACKAGE/"js/app.js").read_text(encoding="utf-8")
        cls.adapter=(PACKAGE/"js/maplibre-adapter.js").read_text(encoding="utf-8")
        cls.diagnostics=(PACKAGE/"js/stage-diagnostics.js").read_text(encoding="utf-8")

    def test_app_centers_every_fix_until_gesture_and_locate_resumes(self):
        patched=patch_app(self.app)
        self.assertIn("safeModeGpsFollowEnabled = safeModeMap",patched)
        self.assertIn("const shouldCenter = safeModeGpsFollowEnabled &&",patched)
        self.assertNotIn("safeModeFirstGpsFixPending",patched)
        self.assertIn("NaviMapLibre.setGpsFollowEnabled(true)",patched)
        self.assertIn("NaviMapLibre.resetUserInteraction()",patched)

    def test_adapter_reports_following_paused_and_off_without_coordinates(self):
        patched=patch_adapter(self.adapter)
        self.assertIn('cameraFollow: !gpsFollowEnabled ? "off" : (userInteractedWithMap ? "paused" : "following")',patched)
        self.assertIn("function setGpsFollowEnabled(enabled)",patched)
        self.assertNotIn("lastGpsPosition.lon",patched[patched.index("function getGpsDiagnostics()"):patched.index("function updateGpsMarkerRender()")])

    def test_diagnostics_allowlist_includes_only_camera_follow_enum(self):
        patched=patch_diagnostics(self.diagnostics)
        self.assertIn('cameraFollow: ["off", "following", "paused"]',patched)
        self.assertIn('" · cameraFollow=" + s.map.cameraFollow',patched)

    def test_all_patches_are_idempotent(self):
        self.assertEqual(patch_app(patch_app(self.app)),patch_app(self.app))
        self.assertEqual(patch_adapter(patch_adapter(self.adapter)),patch_adapter(self.adapter))
        self.assertEqual(patch_diagnostics(patch_diagnostics(self.diagnostics)),patch_diagnostics(self.diagnostics))

    def test_partial_state_migrations_fail_closed(self):
        app=patch_app(self.app)
        with self.assertRaises(ValueError):
            patch_app(app.replace("NaviMapLibre.setGpsFollowEnabled(true);","NaviMapLibre.setGpsFollowEnabled(false);"))
        adapter=patch_adapter(self.adapter)
        with self.assertRaises(ValueError):
            patch_adapter(adapter.replace('cameraFollow: !gpsFollowEnabled ?', 'cameraFollowBROKEN: !gpsFollowEnabled ?'))

if __name__=="__main__":unittest.main(verbosity=2)
