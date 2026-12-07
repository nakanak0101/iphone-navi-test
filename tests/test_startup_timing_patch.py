from __future__ import annotations
import importlib.util
import tempfile
import unittest
from pathlib import Path

PATCHER_PATH = Path(__file__).resolve().parents[1] / "tools" / "apply_startup_timing_patch.py"
SPEC = importlib.util.spec_from_file_location("startup_timing_patch", PATCHER_PATH)
PATCHER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PATCHER)

APP = """(() => {
  const $=id=>document.getElementById(id);
  async function loadOfflineRegion(region){
    const blob=await NaviDataManager.getAsset(region,region+"-routing");
    if(!blob)throw new Error("道路データが保存されていません");
    let raw=JSON.parse(await decodePackageJSON(blob));
    graph=NaviOSMGraph.toGraph(raw,{consume:true});
    raw=null;
    activeRoute=null;activeRouteGraph=graph;destinationSnaps=[];
    progressMonitor=NaviNavigation.createProgressMonitor();lastAnnouncedManeuver="";
    $("remaining").textContent="--";$("eta").textContent="--";
    const poiBlob=await NaviDataManager.getAsset(region,region+"-poi");
    activePois=poiBlob?JSON.parse(await decodePackageJSON(poiBlob)):[];
    const addressBlob=await NaviDataManager.getAsset(region,region+"-addresses");
    activeAddresses=addressBlob?JSON.parse(await decodePackageJSON(addressBlob)):[];
    const restrictions=Number(graph.metadata?.restrictionRelationsFound||0);
    const compiled=Number(graph.metadata?.turnRestrictionsCompiled||graph.turnRestrictions?.length||0);
    const unsupported=Number(graph.metadata?.turnRestrictionsUnsupported||0);
    const outside=Number(graph.metadata?.turnRestrictionsOutsideGraph||0);
    $("mapLegend").textContent="OSM道路データ · "+region+" · 右左折規制 "+compiled+"件対応";
    if(restrictions) status("右左折規制");
    const tileBlob=await NaviDataManager.getAsset(region,region);
    $("mapLibre").hidden=true;$("mapCanvas").style.visibility="visible";
    if(tileBlob && NaviMapLibre.available()){
      try{
        $("mapLibre").hidden=false;
        const mapInfo=await NaviMapLibre.init(region,tileBlob);
        NaviMapLibre.setViewMode(viewMode);
        NaviMapLibre.setFollowHeading(followHeading);
        NaviMapLibre.setBuildingsEnabled(buildings3d);
        $("mapCanvas").style.visibility="hidden";
        if(!mapInfo.buildingsAvailable) status("3D unavailable");
      }catch(err){
        $("mapLibre").hidden=true;$("mapCanvas").style.visibility="visible";
        $("mapLegend").textContent="ベクトル地図読込失敗";
        console.warn(err);
      }
    }
    return graph;
  }
  async function decodePackageJSON(blob){ return blob.text(); }
})();"""

class StartupTimingPatchTests(unittest.TestCase):
    def test_patch_is_additive_and_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            app = Path(directory)
            (app / "js").mkdir()
            target = app / "js" / "app.js"
            target.write_text(APP, encoding="utf-8")
            self.assertTrue(PATCHER.apply(app))
            patched = target.read_text(encoding="utf-8")
            self.assertFalse(PATCHER.apply(app))
            self.assertEqual(target.read_text(encoding="utf-8"), patched)
            for stage in ("routing-blob-read", "routing-decompress", "routing-json-parse",
                          "routing-graph-convert", "poi-decompress", "poi-json-parse",
                          "address-decompress", "address-json-parse", "pmtiles-blob-read",
                          "pmtiles-map-init", "navigation-ready"):
                self.assertIn(stage, patched)
            for marker in ("jsHeapBeforeBytes", "jsHeapAfterBytes", "jsHeapDeltaBytes",
                           "poiText=null", "addressText=null"):
                self.assertIn(marker, patched)
            self.assertNotIn("Object.keys(graph.nodes", patched,
                "startup diagnostics must not allocate a full node-key array")
            self.assertIn("NaviOSMGraph.toGraph(raw,{consume:true})", patched)
            self.assertIn("raw=null", patched)

    def test_rejects_unknown_source_shape_without_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            app = Path(directory)
            (app / "js").mkdir()
            target = app / "js" / "app.js"
            target.write_text("(() => { const $=id=>document.getElementById(id); })();", encoding="utf-8")
            before = target.read_text(encoding="utf-8")
            with self.assertRaises(ValueError):
                PATCHER.apply(app)
            self.assertEqual(target.read_text(encoding="utf-8"), before)

if __name__ == "__main__":
    unittest.main()
