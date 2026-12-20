#!/usr/bin/env python3
from pathlib import Path
import os
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from apply_poi_address_lazy_load_patch import patch

APP_FIXTURE='''(() => {
  let graph=NaviGraph, activePois=[], activeAddresses=[], destinationSnaps=[];
  async function loadOfflineRegion(region){
    const blob=await NaviDataManager.getAsset(region,region+"-routing");
    if(!blob)throw new Error("道路データが保存されていません");
    let raw=JSON.parse(await decodePackageJSON(blob));
    graph=NaviOSMGraph.toGraph(raw,{consume:true});
    raw=null;
    const poiBlob=await NaviDataManager.getAsset(region,region+"-poi");
    activePois=poiBlob?JSON.parse(await decodePackageJSON(poiBlob)):[];
    const addressBlob=await NaviDataManager.getAsset(region,region+"-addresses");
    activeAddresses=addressBlob?JSON.parse(await decodePackageJSON(addressBlob)):[];
    const restrictions=Number(graph.metadata?.restrictionRelationsFound||0);
  }
  async function decodePackageJSON(blob){return blob.text()}
  function status(t){$("statusLine").textContent=t}
  function routeTo(destination){
    let result=null;
    if(graph.region){
      const hits=NaviOSMGraph.searchName(activePois.concat(activeAddresses),destination,1);
      if(!hits.length)return;
    }else{
      result=null;
    }
    activeRoute=result;renderActiveRoute(true);
  }
  function updateProgressGuidance(){}
  function startDemo(){
    stopDemo();if(!activeRoute)routeTo("千葉駅");
    if(!activeRoute)return;
  }
})();'''

class LazyLoadPatchTests(unittest.TestCase):
    def assert_lazy_contract(self, original):
        patched=patch(original)
        self.assertIn("async function ensureSearchData(region)",patched)
        self.assertIn("if(poiBlob){",patched)
        self.assertIn("for(let i=0;i<addresses.length;i++)pois.push(addresses[i])",patched)
        self.assertIn("activeSearchRecords=pois",patched)
        self.assertNotIn("activePois",patched)
        self.assertNotIn("activeAddresses",patched)
        self.assertIn("await ensureSearchData(routeRegion)",patched)
        self.assertIn("async function routeTo(destination)",patched)
        self.assertIn("    try{\n    let result=null;",patched)
        self.assertIn("    }catch(error){",patched)
        self.assertIn("目的地検索またはルート計算に失敗しました:",patched)
        self.assertIn("async function startDemo()",patched)
        self.assertIn('await routeTo("千葉駅")',patched)
        self.assertEqual(patch(patched),patched)
        return patched

    def test_patch_fixture_and_idempotency(self):
        self.assert_lazy_contract(APP_FIXTURE)

    def test_exact_run165_app_source_and_callers(self):
        app_dir=os.environ.get("APP_DIR")
        if not app_dir:
            self.skipTest("APP_DIR is not set")
        app_path=Path(app_dir)/"js"/"app.js"
        self.assertTrue(app_path.is_file(),"the exact packaged app.js is present")
        original=app_path.read_text(encoding="utf-8")
        patched=self.assert_lazy_contract(original)
        self.assertEqual(original.count("routeTo("),5,"all five original routeTo references are known")
        self.assertIn('$("routeBtn").addEventListener("click",()=>routeTo(',patched)
        self.assertIn('$("demoBtn").addEventListener("click",startDemo)',patched)
        self.assertIn('async function startDemo(){\n    stopDemo();if(!activeRoute)await routeTo("千葉駅");',patched)
        self.assertEqual(patched.count("routeTo("),5,"patch does not add or lose route call sites")

    def test_unknown_source_fails_closed(self):
        with self.assertRaises(ValueError):
            patch("(() => {})();")

if __name__=="__main__":
    unittest.main()
