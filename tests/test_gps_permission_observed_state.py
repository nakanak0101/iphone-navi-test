from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from apply_gps_permission_observed_state import patch_app,patch_stage

PACKAGE=Path(sys.argv[1]) if len(sys.argv)>1 else None
if len(sys.argv)>1:sys.argv=sys.argv[:1]

class GpsObservedPermissionPatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if PACKAGE is None:raise RuntimeError("package directory argument is required")
        cls.app=(PACKAGE/"js/app.js").read_text(encoding="utf-8")
        cls.stage=(PACKAGE/"js/stage-diagnostics.js").read_text(encoding="utf-8")

    def test_permissions_api_denied_does_not_stop_active_gps(self):
        patched=patch_app(self.app)
        self.assertIn("// Permissions API is advisory.",patched)
        self.assertNotIn('if (gpsPermissionApiState === "denied") return false;',patched)
        locate_start=patched.index("function locateCurrentPosition")
        locate_end=patched.find("function handleGpsPosition",locate_start+len("function locateCurrentPosition"))
        self.assertGreater(locate_end,locate_start)
        locate_block=patched[locate_start:locate_end]
        self.assertNotIn('gpsPermissionApiState === "denied"',locate_block)

    def test_real_geolocation_success_restores_observed_permission_and_mismatch(self):
        patched=patch_app(self.app)
        self.assertIn('gpsDiagnosticState.permission = "granted";',patched)
        self.assertIn('gpsLastActualPermissionState = "granted";',patched)
        self.assertIn("refreshGpsPermissionMismatch();",patched)

    def test_code_one_is_the_only_actual_permission_denial(self):
        patched=patch_app(self.app)
        self.assertIn('if (code === 1) {\n      gpsDiagnosticState.permission = "denied";',patched)

    def test_permission_retry_is_rate_limited_and_events_are_bounded(self):
        patched=patch_app(self.app)
        self.assertIn("now - gpsLastPermissionAttemptAt < 10000",patched)
        self.assertIn("if (gpsEventHistory.length > 10) gpsEventHistory.shift();",patched)
        self.assertIn("code: code === 1 || code === 2 || code === 3 ? code : null",patched)

    def test_diagnostics_whitelist_excludes_free_form_values(self):
        patched=patch_stage(self.stage)
        self.assertIn('recentEvents: "gpsEvents"',patched)
        self.assertIn('permissionMismatch: "boolean"',patched)
        self.assertIn('deviceClass: ["iphone", "ipad", "other"]',patched)
        self.assertIn('launchMode: ["browser", "home-screen", "unknown"]',patched)
        self.assertIn("Object.keys(item).sort().join(\",\") === \"ageSec,code,kind\"",patched)
        self.assertNotIn("userAgent",patched[patched.index("function probeText"):patched.index("function renderProbeOutput")])

    def test_patchers_are_idempotent(self):
        self.assertEqual(patch_app(patch_app(self.app)),patch_app(self.app))
        self.assertEqual(patch_stage(patch_stage(self.stage)),patch_stage(self.stage))

if __name__=="__main__":unittest.main(verbosity=2)
