#!/usr/bin/env python3
import importlib.util, unittest
from pathlib import Path
MODULE = Path(__file__).parents[1] / "tools" / "apply_safe_mode_ui_strings_patch.py"
spec = importlib.util.spec_from_file_location("safe_mode_ui_patch", MODULE)
patcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(patcher)
SOURCE = '''const legend = "オフライン地図のみ ‼ number ペ刖のリーーリした ‼ 経路データ Safe Mode";
function failure(message) {
  return message + " 同じ失敗が" + count +
      "回続いています。設定から保存済み道路データを削除して再ダウンロードしてください。" +
      " CSR方式は実験フラグがONの場合だけ試せます（既定OFF）。";
}
'''
class SafeModeUiStringPatchTests(unittest.TestCase):
    def test_repairs_legend_and_removes_nonexistent_csr_hint(self):
        result = patcher.patch_source(SOURCE)
        self.assertIn("オフライン地図のみ · 道路データは未読込（Safe Mode）", result)
        self.assertIn("同じ失敗が", result)
        self.assertNotIn("CSR方式は実験フラグ", result)
        self.assertNotIn("‼", result)
        self.assertNotIn("ペ刖", result)
    def test_idempotent(self):
        once = patcher.patch_source(SOURCE)
        self.assertEqual(patcher.patch_source(once), once)
    def test_unknown_source_fails_closed(self):
        with self.assertRaises(ValueError): patcher.patch_source('const legend = "different";')
if __name__ == "__main__":
    unittest.main(verbosity=2)
