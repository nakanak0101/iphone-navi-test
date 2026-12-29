from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apply_installed_asset_integrity_patch import patch_data_manager, patch_app, patch_index

MANAGER = '''  async function installed(region){
    const db=await openDB();
    return new Promise((resolve,reject)=>{
      const req=db.transaction(STORE).objectStore(STORE).get("region:"+region+":manifest");
      req.onsuccess=()=>resolve(req.result||null);req.onerror=()=>reject(req.error);
    });
  }
  async function download(region){
    let previousManifest=null;
    previousManifest=await installed(region);
    await putAsset(key,blob,{name:file.name,type:file.type||blob.type,region,version:pkg.version});
    for(const region of REGION_KEYS){
      const manifest=await installed(region);
      for(const key of manifest?.files||[])referenced.add(key);
    }
  }
  async function remove(region){
    const manifest=await installed(region);
    if(manifest?.files)await deleteKeys(manifest.files);
  }
  async function getPMTilesSource(region,key){
    if(!REGION_KEYS.includes(region))throw new Error("未対応の地域です");
    const manifest=await installed(region);
    const storageKey=manifest?.assets?.[key]||("region:"+region+":"+key);
    const record=await getStoredValue(storageKey);
    return createPMTilesSourceFromRecord(region,storageKey,record);
  }
  return {download,cancel,remove,installed,getAsset,getPMTilesSource,storageEstimate,formatBytes,getCatalog};
'''

APP = '''  const selectedRegion=()=>document.querySelector('input[name="region"]:checked')?.value||"chiba";
  $("settingsBtn").addEventListener("click",()=>$("settingsDialog").showModal());
  async function refreshStorage(){}
  $("downloadRegion").addEventListener("click",async()=>{
      try {
        // download flow
    }finally{btn.disabled=false;$("cancelDownload").disabled=true;refreshStorage()}
  });
  $("deleteRegion").addEventListener("click",async()=>{
    try{}catch(e){}
    refreshStorage();
  });
  document.querySelectorAll('input[name="region"]').forEach(el=>el.addEventListener("change",async()=>{
    try{ await NaviDataManager.installed(selectedRegion()); }catch(e){}
  }));
  refreshStorage();
  $("closeSettings").addEventListener("click",()=>$("settingsDialog").close());
  function clearGraphBootAttempt() {
    const retry = $("retryGraphBoot");
    if (retry) retry.hidden = true;
    const notice = $("graphBootSafeNotice");
  }
  function showGraphBootSafeMode(message) {
    $("retryGraphBoot").hidden = false;
    $("turnInstruction").textContent = "道路データ Safe Mode";
  }
  const retryGraphBootButton = $("retryGraphBoot");
  retryGraphBootButton.addEventListener("click", async () => {
    try {
      const saved = await NaviDataManager.installed("chiba");
      if (!saved) {
        throw new Error("千葉県のオフラインデータが見つかりません。先に地域データをダウンロードしてください");
      }
      await loadOfflineRegion("chiba");
    } catch (error) {
      console.warn("Manual offline region retry failed", error);
      showGraphBootSafeMode("道路データの再読み込みに失敗しました。Safe Modeを維持します: " + error.message);
    }
  });
  (async()=>{
      try{
        const saved=await NaviDataManager.installed("chiba");
        if(saved){
          status("保存済みの千葉県データを読み込み中…");
          await loadOfflineRegion("chiba");
          $("turnInstruction").textContent="目的地を入力してください";
          status("千葉県の保存済みオフラインデータを読み込みました。GPS測位後に目的地を検索できます");
        }else{
          routeTo("千葉駅");
        }
      }catch(error){
        console.warn("Offline region restore failed",error);
        showGraphBootSafeMode("保存データの読み込みに失敗しました。自動再試行を停止しました: " + error.message);
      }
  })();
'''

INDEX = '''<section id="graphBootSafeNotice"><button id="retryGraphBoot" class="primary" type="button" hidden>道路データを再試行</button></section>
<div id="downloadStatus" class="download-status" role="status">地域データはまだ保存されていません。</div>
      <div class="data-actions">
        <button id="downloadRegion" class="primary" type="button">選択地域をダウンロード</button>
        <button id="cancelDownload" type="button" disabled>中止</button>
        <button id="deleteRegion" type="button">保存データ削除</button>
      </div>'''

class InstalledAssetIntegrityPatchTests(unittest.TestCase):
    def test_manager_reads_every_asset_and_pmtiles_chunk_without_changing_schema(self):
        patched = patch_data_manager(MANAGER)
        self.assertIn("async function readManifest(region)", patched)
        self.assertIn("async function inspectInstalled(region)", patched)
        self.assertIn('status:"missing"', patched)
        self.assertIn('status:"partial"', patched)
        self.assertIn('?"complete":"partial"', patched)
        self.assertIn("store.getKey(chunkKey)", patched)
        self.assertIn("const keyRequest=store.getKey(key)", patched)
        self.assertIn("recordValue.storedBytes!==bytes", patched)
        self.assertIn("recordValue.region!==region", patched)
        self.assertIn("recordValue.version!==manifest.version", patched)
        self.assertIn("recordValue.sha256Chunks.some", patched)
        self.assertIn("count<=100000", patched)
        self.assertIn("expectedCount", patched)
        self.assertIn("async function verifyStoredPMTiles(region,storageKey,record)", patched)
        self.assertIn("const manifest=await readManifest(region);", patched)
        self.assertIn("if(!await verifyStoredPMTiles(region,storageKey,record))return null;", patched)
        self.assertIn("chunkCount>100000", patched)
        self.assertIn("Number.isSafeInteger(metaValue.bytes)", patched)
        self.assertIn("previousManifest=await readManifest(region);", patched)
        self.assertIn("const manifest=await readManifest(region);", patched)
        self.assertIn("bytes:file.bytes,sha256:file.sha256||null", patched)
        self.assertIn("inspectInstalled,getAsset", patched)
        self.assertIn("async function readStoredAssetSize(storageKey,signal)", patched)
        self.assertIn("async function verifyStoredAssetSizes(region,options={})", patched)
        self.assertIn("verifyStoredAssetSizes,getAsset", patched)
        self.assertIn("store.get(storageKey)", patched)
        self.assertIn("stored.size", patched)
        self.assertIn("signal.addEventListener(\"abort\",abortTransaction", patched)
        self.assertEqual(patch_data_manager(patched), patched)

    def test_app_status_checks_all_assets_and_avoids_race_or_download_override(self):
        patched = patch_app(APP)
        self.assertIn("async function refreshInstalledStatus()", patched)
        self.assertIn("NaviDataManager.inspectInstalled(region)", patched)
        self.assertIn("一部のみ保存", patched)
        self.assertIn("件の保存記録を確認", patched)
        self.assertIn("保存状態を確認できません（内部エラー）", patched)
        self.assertIn("NaviDataManager.verifyStoredAssetSizes(region", patched)
        self.assertIn("詳しい検査を中止しました", patched)
        self.assertIn("storedDataInspectController.abort()", patched)
        self.assertIn("partialStorage", patched)
        self.assertIn('$("settingsBtn").addEventListener("click",()=>{refreshInstalledStatus();$("settingsDialog").showModal()});', patched)
        self.assertIn("change", patched)
        self.assertIn("refreshInstalledStatus()", patched)
        self.assertIn("button&&button.disabled", patched)
        self.assertIn("inspection.status === \"partial\"", patched)
        self.assertIn('inspection.status !== "complete"', patched)
        self.assertIn("showGraphBootSafeMode(\"千葉県の保存データが一部欠損しています。設定から不足データを確認してください\", { partialStorage: true })", patched)
        self.assertIn("if(!NaviMapLibre.isReady())loadOfflineMapOnly(\"chiba\")", patched)
        self.assertIn('NaviDataManager.inspectInstalled("chiba")', patched)
        self.assertIn("await loadOfflineMapOnly(\"chiba\")", patched)
        self.assertIn("Safe Modeを維持します", patched)
        self.assertEqual(patch_app(patched), patched)

    def test_index_initial_text_is_neutral_and_idempotent(self):
        patched = patch_index(INDEX)
        self.assertIn("地域データの保存状態を確認中", patched)
        self.assertNotIn("まだ保存されていません", patched)
        self.assertIn("openSettingsFromSafeMode", patched)
        self.assertIn("inspectStoredData", patched)
        self.assertIn("cancelStoredDataInspect", patched)
        self.assertIn("storedDataInspectProgress", patched)
        self.assertEqual(patch_index(patched), patched)

    def test_unknown_source_fails_closed(self):
        with self.assertRaises(ValueError):
            patch_data_manager("window.NaviDataManager={};")
        with self.assertRaises(ValueError):
            patch_app("window.app={};")
        with self.assertRaises(ValueError):
            patch_index("<div></div>")

if __name__ == "__main__":
    unittest.main(verbosity=2)
