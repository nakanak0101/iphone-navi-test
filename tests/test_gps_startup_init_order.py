from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from apply_gps_startup_init_order import patch_app

PACKAGE=Path(sys.argv[1]) if len(sys.argv)>1 else None
if len(sys.argv)>1:sys.argv=sys.argv[:1]

class GpsStartupInitOrderPatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if PACKAGE is None:raise RuntimeError("package directory argument is required")
        cls.original=(PACKAGE/"js/app.js").read_text(encoding="utf-8")

    def test_startup_call_is_after_state_declarations_and_caught(self):
        patched=patch_app(self.original)
        call=patched.index("refreshGpsPermissionDiagnostic().catch(() =>")
        for name in ("gpsPermissionApiState","gpsPermissionObject","gpsPermissionChangeHandler",
                     "userWantsGps","gpsState"):
            self.assertLess(patched.index("let "+name),call,name+" must be declared before invocation")
        self.assertIn("watching=false",patched[:call])
        self.assertNotIn("\n  refreshGpsPermissionDiagnostic();",patched)

    def test_patch_is_idempotent(self):
        patched=patch_app(self.original)
        self.assertEqual(patch_app(patched),patched)

    def test_uncaught_or_duplicate_startup_calls_fail_closed(self):
        patched=patch_app(self.original)
        broken=patched.replace("refreshGpsPermissionDiagnostic().catch(() =>",
            "refreshGpsPermissionDiagnostic();\n  refreshGpsPermissionDiagnostic().catch(() =>",1)
        with self.assertRaises(ValueError):
            patch_app(broken)

if __name__=="__main__":unittest.main(verbosity=2)
