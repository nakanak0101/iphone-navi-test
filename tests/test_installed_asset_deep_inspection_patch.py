from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from apply_installed_asset_deep_inspection_patch import patch_data_manager,patch_app,patch_index

MANAGER='''  async function installed(region){
    const inspection=await inspectInstalled(region);
    return inspection.status==="complete"?inspection.manifest:null;
  }
  return {download,cancel,remove,installed,inspectInstalled,getAsset,getPMTilesSource,storageEstimate,formatBytes,getCatalog};
'''
APP='''  function formatInstalledStatus(region,inspection){
    return region+" "+inspection.status;
  }
  async function refreshInstalledStatus(){
    const inspection=await NaviDataManager.inspectInstalled(region);
    const message=formatInstalledStatus(region,inspection);
    $("downloadStatus").textContent=message;
  }
'''
INDEX='''<div id="downloadStatus" class="download-status" role="status">地域データの保存状態を確認中…</div>'''

class InstalledAssetDeepInspectionPatchTests(unittest.TestCase):
    def test_data_manager_exports_read_only_sequential_api_idempotently(self):
        once=patch_data_manager(MANAGER)
        self.assertIn("async function inspectInstalledDeep(region,options={})",once)
        self.assertIn("async function readInspectionValue(storageKey,signal)",once)
        self.assertIn("tx.objectStore(STORE).get(storageKey)",once)
        self.assertIn("storedByteLength(stored)",once)
        self.assertIn("inspectionAssetPriority(meta&&meta.name)",once)
        self.assertIn("inspectInstalled,inspectInstalledDeep,getAsset",once)
        self.assertNotIn("store.put(",once)
        self.assertNotIn("store.delete(",once)
        self.assertEqual(patch_data_manager(once),once)

    def test_app_adds_manual_progress_cancel_and_mismatch_feedback(self):
        once=patch_app(APP)
        self.assertIn("runStoredDataDeepInspection",once)
        self.assertIn("NaviDataManager.inspectInstalledDeep(region",once)
        self.assertIn("cancel.hidden=false",once)
        self.assertIn("storedDataInspectionController.abort()",once)
        self.assertIn("サイズ不一致 ",once)
        self.assertIn("lastDeepInspectionByRegion",once)
        self.assertIn("formatDeepInspectionStatus(region,deep)",once)
        self.assertIn('addEventListener("click",runStoredDataDeepInspection)',once)
        self.assertEqual(patch_app(once),once)

    def test_index_adds_only_user_invoked_inspection_controls(self):
        once=patch_index(INDEX)
        self.assertIn("保存データを詳しく検査",once)
        self.assertIn("検査を中断",once)
        self.assertIn("storedDataInspectProgress",once)
        self.assertEqual(patch_index(once),once)

    def test_partial_source_fails_closed(self):
        with self.assertRaises(ValueError):patch_data_manager("window.manager={};")
        with self.assertRaises(ValueError):patch_app("window.app={};")
        with self.assertRaises(ValueError):patch_index("<div></div>")

if __name__=="__main__":unittest.main(verbosity=2)
