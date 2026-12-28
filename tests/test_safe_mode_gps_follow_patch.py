#!/usr/bin/env python3
import importlib.util
import unittest
from pathlib import Path

PATCHER = Path(__file__).parents[1] / "tools/apply_safe_mode_gps_follow_patch.py"
spec = importlib.util.spec_from_file_location("safe_mode_gps_follow_patch", PATCHER)
patcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(patcher)

ADAPTER = """let lastGpsPosition = null, lastGpsSetAt = null;
async function init() {
    ready = false;
    state.buildingsAvailable = false;
  map = new MockMap();
    map.addControl(new maplibregl.NavigationControl({ visualizePitch: true, showCompass: true }), "bottom-right");
}
""" + patcher.OLD_ADAPTER_SET_GPS + """
function setViewMode() {}
return { zoomBy, resetNorth, isReady, getState, getGpsDiagnostics };
"""

APP = """  let activeRoute=null,activeRouteGraph=null,simTimer=null,simIndex=0,voice=true,watching=false;
  function handleGpsPosition(raw){
""" + """    if (graph.region) NaviMapLibre.setGps(matched.lon,matched.lat,p.heading,p.speed);
    } else if (NaviMapLibre.isReady()) {
      // Safe Mode can show the MapLibre basemap without loading the routing graph.
      // Send the live fix to the renderer that is actually visible.
      NaviMapLibre.setGps(p.lon, p.lat, p.heading, p.speed);
    } else {""" + """
  }
  $("stopBtn").addEventListener("click",()=>{stopDemo();NaviGPS.stop();watching=false;gpsFilter.reset();progressMonitor=NaviNavigation.createProgressMonitor();status("案内を停止しました")});
  $("locateBtn").addEventListener("click",()=>{
    if(watching){NaviGPS.stop();watching=false;gpsFilter.reset();progressMonitor=NaviNavigation.createProgressMonitor();status("GPS停止");return}
    gpsFilter.reset();progressMonitor=NaviNavigation.createProgressMonitor();
    watching=NaviGPS.start(handleGpsPosition,e=>{recordGpsDiagnosticError(e);status("GPSエラー: "+e.message);});
    refreshGpsPermissionDiagnostic();
    if(watching)status("GPS測位を開始しました。位置情報の許可が必要です");
  });
"""

INDEX = """<dialog id="settingsDialog">
    <hr class="settings-divider">
    <section class="data-manager">
    </section>
  </dialog>
  <button id="locateBtn" aria-label="現在地・GPS">◎</button>
"""

class SafeModeGpsFollowPatchTests(unittest.TestCase):
    def test_adapter_patch_preserves_default_center_and_adds_opt_out(self):
        result = patcher.patch_adapter(ADAPTER)
        self.assertIn("options.center !== false", result)
        self.assertIn("function centerOnGps(options = {})", result)
        self.assertIn("Math.max(map.getZoom(), requestedZoom)", result)
        self.assertIn("hasUserInteractedWithMap, resetUserInteraction", result)
        self.assertIn('["dragstart", "zoomstart", "rotatestart", "pitchstart"]', result)
        self.assertEqual(patcher.patch_adapter(result), result)

    def test_app_patch_changes_only_safe_mode_camera_and_locate_controls(self):
        result = patcher.patch_app(APP)
        self.assertIn("safeModeFirstGpsFixPending", result)
        self.assertIn("setGps(p.lon, p.lat, p.heading, p.speed, { center: shouldCenter })", result)
        self.assertIn("NaviMapLibre.setGps(matched.lon,matched.lat,p.heading,p.speed);", result)
        self.assertIn('$("locateBtn").addEventListener("click", locateCurrentPosition)', result)
        self.assertIn('$("stopGpsBtn").addEventListener("click", () => stopGpsWatch(true))', result)
        self.assertIn('status("位置情報が許可されていません")', result)
        self.assertEqual(patcher.patch_app(result), result)

    def test_index_adds_settings_stop_control_and_correct_aria_label(self):
        result = patcher.patch_index(INDEX)
        self.assertIn('id="stopGpsBtn"', result)
        self.assertIn("GPSを停止", result)
        self.assertIn('aria-label="現在地へ移動"', result)
        self.assertEqual(patcher.patch_index(result), result)

    def test_unknown_adapter_source_fails_closed(self):
        with self.assertRaises(ValueError):
            patcher.patch_adapter("window.NaviMapLibre = {};")

if __name__ == "__main__":
    unittest.main(verbosity=2)
