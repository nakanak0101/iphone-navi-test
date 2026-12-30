from pathlib import Path
import sys
import tempfile
import shutil
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from apply_gps_diagnostics_wrap import patch_css,patch_stage,patch_dir

PACKAGE=Path(sys.argv[1]) if len(sys.argv)>1 else None
if len(sys.argv)>1:sys.argv=sys.argv[:1]

class GpsDiagnosticsWrapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if PACKAGE is None:raise RuntimeError("package directory argument is required")
        cls.css=(PACKAGE/"css/navi.css").read_text(encoding="utf-8")
        cls.stage=(PACKAGE/"js/stage-diagnostics.js").read_text(encoding="utf-8")

    def test_pre_elements_wrap_on_narrow_screens(self):
        patched=patch_css(self.css)
        for value in ("#diagnosticsOutput","#gpsDiagnosticsOutput","white-space: pre-wrap",
                      "overflow-wrap: anywhere","max-width: 100%","font-size: 12px"):
            self.assertIn(value,patched)

    def test_diagnostic_output_is_grouped_vertically(self):
        patched=patch_stage(self.stage)
        for value in ('"【GPS】"','"【地図】"','"【ビルド】"',
                      '"【保存】 保存状態は設定画面で確認できます"','"【起動】"'):
            self.assertIn(value,patched)

    def test_patch_is_idempotent_and_fail_closed(self):
        css=patch_css(self.css);stage=patch_stage(self.stage)
        self.assertEqual(patch_css(css),css)
        self.assertEqual(patch_stage(stage),stage)
        broken=css.replace("overflow-wrap: anywhere","overflow-wrap: normal")
        with self.assertRaises(ValueError):patch_css(broken)

if __name__=="__main__":unittest.main(verbosity=2)
