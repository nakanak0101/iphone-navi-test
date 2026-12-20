#!/usr/bin/env python3
from pathlib import Path
import sys
import tempfile
import shutil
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
    if(graph.region){
      const hits=NaviOSMGraph.searchName(activePois.concat(activeAddresses),destination,1);
      if(!hits.length)return;
    }
  }
  function startDemo(){
    stopDemo();if(!activeRoute)routeTo("千葉駅");
    if(!activeRoute)return;
  }
})();'''

class LazyLoadPatchTests(unittest.TestCase):
    def test_patch_defers_poi_address_and_makes_search_async(self):
        patched=patch(APP_FIXTURE)
        self.assertNotIn('const poiBlob=await NaviDataManager.getAsset(region,"-poi")',patched)
        self.assertIn("async function ensureSearchData(region)",patched)
        self.assertIn("for(let i=0;i<addresses.length;i++)pois.push(addresses[i])",patched)
        self.assertIn("activeSearchRecords=pois",patched)
        self.assertNotIn("activePois",patched)
        self.assertNotIn("activeAddresses",patched)
        self.assertIn("await ensureSearchData(routeRegion)",patched)
        self.assertIn("async function routeTo(destination)",patched)
        self.assertIn('async function startDemo()',patched)
        self.assertIn('await routeTo("千葉駅")',patched)
        self.assertEqual(patch(patched),patched)

    def test_unknown_source_fails_closed(self):
        with self.assertRaises(ValueError): patch("(() => {})();")

if __name__=="__main__": unittest.main()
