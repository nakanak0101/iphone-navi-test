from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from apply_storage_persistence_patch import patch_app, patch_storage


STORAGE = '''window.NaviStorage = (() => {
  async function put(key,value){ return true; }
  async function get(key){ return null; }
  async function estimate(){
    if(navigator.storage?.estimate) return navigator.storage.estimate();
    return null;
  }
  async function persist(){
    if(navigator.storage?.persist) return navigator.storage.persist();
    return false;
  }
  return {put,get,estimate,persist};
})();'''


APP = '''  async function refreshStorage(){
    const estimate=await NaviDataManager.storageEstimate();
    if(!estimate){$("storageUsage").textContent="保存容量情報は取得できません";return}
    $("storageUsage").textContent="使用容量を表示";
  }
  $("refreshStorage").addEventListener("click",refreshStorage);
  $("downloadRegion").addEventListener("click",async()=>{
    try{
      const result=await NaviDataManager.download(region,p=>{
        bar.style.width=p.percent+"%";
      });
    }catch(e){}
  });
  NaviStorage.persist().then(v=>{if(v)status("ローカル保存領域の永続化を要求済み")}).catch(()=>{});
'''


class StoragePersistencePatchTests(unittest.TestCase):
    def test_storage_api_exposes_request_and_current_state(self):
        patched = patch_storage(STORAGE)
        self.assertIn("async function persisted()", patched)
        self.assertIn("async function requestPersistence()", patched)
        self.assertIn("await storage.persist()", patched)
        self.assertIn("await persisted()", patched)
        self.assertIn("persisted,requestPersistence", patched)
        self.assertEqual(patch_storage(patched), patched)

    def test_app_reports_persistent_and_best_effort_storage_states(self):
        patched = patch_app(APP)
        self.assertIn('typeof NaviStorage.persisted==="function"?await NaviStorage.persisted().catch(()=>null):null', patched)
        self.assertIn('typeof NaviStorage.persisted==="function"?await NaviStorage.persisted().catch(()=>null):null', patched)
        self.assertIn("永続化済み", patched)
        self.assertIn("永続化未確認", patched)
        self.assertIn("NaviStorage.requestPersistence()", patched)
        self.assertLess(
            patched.index("NaviStorage.requestPersistence()"),
            patched.index("NaviDataManager.download(region,p=>{"),
        )
        self.assertNotIn("NaviStorage.persist().then", patched)
        self.assertEqual(patch_app(patched), patched)

    def test_unknown_source_fails_closed(self):
        with self.assertRaises(ValueError):
            patch_storage("window.NaviStorage = (() => { return {}; })();")
        with self.assertRaises(ValueError):
            patch_app("async function refreshStorage() {}")


if __name__ == "__main__":
    unittest.main()
