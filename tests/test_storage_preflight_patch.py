from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from apply_storage_preflight_patch import patch_app, patch_data_manager


DATA_MANAGER = '''      const total=pkg.files.reduce((n,f)=>n+f.bytes,0);
      if(!Number.isSafeInteger(total))throw new Error("配信パッケージの合計サイズが不正です");
      let received=0;'''


APP = '''      const result=await NaviDataManager.download(region,p=>{
        bar.style.width=p.percent+"%";
        $("downloadStatus").textContent=`${p.file} を保存中 · ${Math.round(p.percent)}%`;
      });'''


class StoragePreflightPatchTests(unittest.TestCase):
    def test_data_manager_uses_estimate_but_only_blocks_known_insufficient_space(self):
        patched = patch_data_manager(DATA_MANAGER)
        self.assertIn("await storageEstimate()", patched)
        self.assertIn('if(available<total)throw new Error("保存容量が不足しています。', patched)
        self.assertIn('phase:"preflight"', patched)
        self.assertIn('phase:"preflight-unavailable"', patched)
        self.assertEqual(patch_data_manager(patched), patched)

    def test_app_displays_preflight_state_and_unknown_estimate_warning(self):
        patched = patch_app(APP)
        self.assertIn('p.phase==="preflight"', patched)
        self.assertIn('p.phase==="preflight-unavailable"', patched)
        self.assertIn("NaviDataManager.formatBytes(p.requiredBytes)", patched)
        self.assertEqual(patch_app(patched), patched)

    def test_unknown_source_fails_closed(self):
        with self.assertRaises(ValueError):
            patch_data_manager("async function download() {}")
        with self.assertRaises(ValueError):
            patch_app("async function onDownload() {}")


if __name__ == "__main__":
    unittest.main()
