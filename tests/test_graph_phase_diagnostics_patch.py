#!/usr/bin/env python3
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from apply_graph_phase_diagnostics_patch import patch_app

APP_FIXTURE='''(() => {
  const $=id=>document.getElementById(id);
  async function loadOfflineRegion(region){
    const blob=await NaviDataManager.getAsset(region,region+"-routing");
    if(!blob)throw new Error("道路データが保存されていません");
    let raw=JSON.parse(await decodePackageJSON(blob));
    graph=NaviOSMGraph.toGraph(raw,{consume:true});
    raw=null;
    activeRoute=null;
  }
})();'''

class GraphPhaseDiagnosticsTests(unittest.TestCase):
    def test_opt_in_phases_and_idempotency(self):
        patched=patch_app(APP_FIXTURE)
        self.assertIn('searchParams.get(NAVI_MEMORY_DIAG_PARAM)==="1"',patched)
        self.assertIn('gzip-decode+utf8-text',patched)
        self.assertIn('json-parse+text-release',patched)
        self.assertIn('graph-conversion',patched)
        self.assertIn('raw-reference-released',patched)
        self.assertIn('routingText=null;',patched)
        self.assertIn('raw=null;',patched)
        self.assertEqual(patch_app(patched),patched)
        self.assertNotIn('console.info("[NaviMemoryPhase]"',APP_FIXTURE)

    def test_unknown_source_fails_closed(self):
        with self.assertRaises(ValueError):
            patch_app('(() => {})();')

    def test_exact_package_source_is_patchable_when_app_dir_is_passed(self):
        if len(sys.argv)<2:
            self.skipTest("APP_DIR argument not supplied")
        app=Path(sys.argv[1])/"js"/"app.js"
        self.assertTrue(app.is_file())
        original=app.read_text(encoding="utf-8")
        patched=patch_app(original)
        self.assertIn('NaviOSMGraph.toGraph(raw,{consume:true})',patched)
        self.assertEqual(patch_app(patched),patched)

if __name__=="__main__":
    unittest.main(argv=[sys.argv[0]])
