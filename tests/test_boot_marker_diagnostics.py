from pathlib import Path
import hashlib, shutil, sys, tempfile, unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from apply_boot_marker_diagnostics import patch_app, patch_adapter, patch_stage, patch_dir, MARKER
PACKAGE=Path(sys.argv[1]) if len(sys.argv)>1 else None
if len(sys.argv)>1: sys.argv=sys.argv[:1]
class BootMarkerDiagnosticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if PACKAGE is None: raise RuntimeError("package directory argument is required")
        cls.app=(PACKAGE/"js/app.js").read_text(encoding="utf-8")
        cls.adapter=(PACKAGE/"js/maplibre-adapter.js").read_text(encoding="utf-8")
        cls.stage=(PACKAGE/"js/stage-diagnostics.js").read_text(encoding="utf-8")
    def test_marker_tri_state_and_interpolated_coordinate_contract(self):
        a=patch_adapter(self.adapter)
        self.assertIn("const renderPosition = displayedGpsPosition || lastGpsPosition;",a)
        self.assertIn("map.project([renderPosition.lon, renderPosition.lat])",a)
        self.assertIn("lastMarkerRendered = null;",a)
        d=patch_stage(self.stage)
        self.assertIn('if (map.markerOnScreen === null || map.markerRendered === null) return "render-pending";',d)
        self.assertIn('if (reason === "map-not-ready" || reason === "render-pending") return "確認待ち";',d)
        self.assertIn('if (reason === "no-callback") return "未測位";',d)
    def test_boot_failure_diagnostic_is_fixed_enum_and_elapsed_time_only(self):
        a=patch_app(self.app)
        for token in (
            "function graphBootFailureCode(error, phase)",
            'case "decompress": return "decompress-error";',
            'case "parse": return "parse-error";',
            'failureCode: "none"',
            "phaseStartedAt: startedAt",
            'stageDiagnostics.setProbe("boot", "failureCode", failureCode);',
            'stageDiagnostics.setProbe("boot", "phaseAgeMs", phaseAgeMs);',
            'options.failureCode'
        ): self.assertIn(token,a)
        self.assertNotIn("error.message;", a[a.index("function graphBootFailureCode"):a.index("function showGraphBootSafeMode")])
    def test_stage_diagnostics_reject_arbitrary_failure_text(self):
        d=patch_stage(self.stage)
        self.assertIn('"failureCode":',d)
        self.assertIn('"phaseAgeMs": "nullableInt"',d)
        self.assertIn("markerStatusLabel",d)
    def test_patchers_are_idempotent_and_partial_changes_fail_closed(self):
        a=patch_app(self.app);m=patch_adapter(self.adapter);d=patch_stage(self.stage)
        self.assertEqual(patch_app(a),a);self.assertEqual(patch_adapter(m),m);self.assertEqual(patch_stage(d),d)
        with self.assertRaises(ValueError): patch_stage(d.replace('function markerStatusLabel(snapshot)','function markerStatusBROKEN(snapshot)'))
        with self.assertRaises(ValueError): patch_adapter(m.replace('const renderPosition = displayedGpsPosition || lastGpsPosition;','const renderPosition = lastGpsPosition;'))
        with self.assertRaises(ValueError): patch_app(a.replace('function graphBootFailureCode(error, phase)','function graphBootFailureCodeBROKEN(error, phase)'))
    def test_full_patch_changes_only_three_diagnostic_runtime_files_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"app";shutil.copytree(PACKAGE,root)
            before={p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*") if p.is_file()}
            self.assertTrue(patch_dir(root))
            after={p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*") if p.is_file()}
            changed={k for k in before if before[k]!=after[k]}
            self.assertEqual(changed,{"js/app.js","js/maplibre-adapter.js","js/stage-diagnostics.js"})
            self.assertFalse(patch_dir(root))
if __name__=="__main__": unittest.main(verbosity=2)
