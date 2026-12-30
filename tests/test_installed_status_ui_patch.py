from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from apply_installed_status_ui_patch import patch_app

PACKAGE=Path(sys.argv[1]) if len(sys.argv)>1 else None
if len(sys.argv)>1:
    sys.argv=sys.argv[:1]

class InstalledStatusUiPatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if PACKAGE is None:
            raise RuntimeError("package directory argument is required")
        cls.original=(PACKAGE/"js/app.js").read_text(encoding="utf-8")

    def test_truthful_record_wording_and_invalid_shape_guard(self):
        patched=patch_app(self.original)
        self.assertIn("件の保存記録を確認",patched)
        self.assertNotIn("ファイル確認",patched)
        self.assertIn("保存状態を確認できません（内部エラー）",patched)
        self.assertNotIn('保存状態を確認できません: "+(error&&error.message',patched)

    def test_partial_safe_mode_button_opens_settings(self):
        patched=patch_app(self.original)
        self.assertIn('retryButton.dataset.action = action',patched)
        self.assertIn('retryGraphBootButton.dataset.action === "settings"',patched)
        self.assertIn('retryGraphBootButton.dataset.action === "settings"',patched)
        self.assertIn('retryButton.textContent = action === "settings" ? "設定を開く" : "道路データを再試行"',patched)
        self.assertIn('{ action: "settings" }',patched)

    def test_clear_safe_mode_restores_retry_action(self):
        patched=patch_app(self.original)
        self.assertIn('retry.dataset.action = "retry"',patched)
        self.assertIn('retry.textContent = "道路データを再試行"',patched)

    def test_patch_is_idempotent_and_unknown_partial_patch_fails_closed(self):
        patched=patch_app(self.original)
        self.assertEqual(patch_app(patched),patched)
        partial=patched.replace('保存状態を確認できません（内部エラー）','保存状態を確認できません')
        with self.assertRaises(ValueError):
            patch_app(partial)

if __name__=="__main__":
    unittest.main(verbosity=2)
