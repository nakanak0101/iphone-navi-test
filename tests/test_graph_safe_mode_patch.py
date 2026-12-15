from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from apply_graph_safe_mode_patch import patch_app, patch_index


class SafeModePatcherTests(unittest.TestCase):
    def test_patch_is_idempotent_and_writes_marker_before_heavy_asset_load(self):
        app=Path(sys.argv[1])/"js"/"app.js"
        original=app.read_text(encoding="utf-8")
        patched=patch_app(original)
        self.assertIn('window.localStorage.setItem(GRAPH_BOOT_KEY,JSON.stringify(marker))',patched)
        self.assertLess(patched.index("setGraphBootPhase(marker,\"fetch\")"),
                        patched.index('NaviDataManager.getAsset(region,region+"-routing")'))
        self.assertIn('setGraphBootPhase(marker,"decompress")',patched)
        self.assertIn('setGraphBootPhase(marker,"parse")',patched)
        self.assertIn('setGraphBootPhase(marker,"convert")',patched)
        self.assertIn('setGraphBootPhase(marker,"index")',patched)
        self.assertIn("completeGraphBoot(marker);",patched)
        self.assertIn("catch(error){activateGraphSafeMode(",patched)
        self.assertEqual(patch_app(patched),patched)

    def test_failed_restore_does_not_trigger_demo_route(self):
        app=Path(sys.argv[1])/"js"/"app.js"
        patched=patch_app(app.read_text(encoding="utf-8"))
        restore=patched[patched.index("const pendingGraphBoot=readGraphBootMarker();"):]
        self.assertNotIn('routeTo("千葉駅")',restore)
        self.assertIn("再試行してください",restore)
        self.assertIn('if(graphBootSafeMode){status("道路データの安全モード中です。再読み込みを実行してください");return;}',patched)

    def test_index_has_one_manual_retry_button(self):
        index=Path(sys.argv[1])/"index.html"
        original=index.read_text(encoding="utf-8")
        patched=patch_index(original)
        self.assertEqual(patched.count('id="retryGraphLoad"'),1)
        self.assertIn("hidden>道路データを再読み込み</button>",patched)
        self.assertEqual(patch_index(patched),patched)


if __name__=="__main__":
    if len(sys.argv)!=2:
        raise SystemExit("usage: test_graph_safe_mode_patch.py <extracted-app-dir>")
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(SafeModePatcherTests)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
