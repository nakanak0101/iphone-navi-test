from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apply_gps_watch_error_recovery import patch_app

APP = '''async function refreshGpsPermissionDiagnostic() {
    if (!navigator.geolocation) {
      gpsDiagnosticState.permission = "unsupported";
      publishGpsProbeState();
      return;
    }
    if (!navigator.permissions || typeof navigator.permissions.query !== "function") {
      gpsDiagnosticState.permission = "prompt";
      publishGpsProbeState();
      return;
    }
    try {
      const permission = await navigator.permissions.query({ name: "geolocation" });
      const value = permission && ["granted", "prompt", "denied"].includes(permission.state)
        ? permission.state : "prompt";
      gpsDiagnosticState.permission = value;
      publishGpsProbeState();
      if (permission && typeof permission.addEventListener === "function")
        permission.addEventListener("change", () => {
          gpsDiagnosticState.permission = ["granted", "prompt", "denied"].includes(permission.state)
            ? permission.state : "prompt";
          publishGpsProbeState();
        });
    } catch (_) {
      gpsDiagnosticState.permission = "prompt";
      publishGpsProbeState();
    }
  }
let safeModeFirstGpsFixPending = false, gpsPermissionDenied = false;
function updateGpsControls() {
    const stopButton = $("stopGpsBtn");
    const gpsStatus = $("gpsWatchStatus");
    const locateButton = $("locateBtn");
    if (stopButton) stopButton.disabled = !watching;
    if (gpsStatus) gpsStatus.textContent = watching ? "GPS測位中" : "GPS停止中";
    if (locateButton) locateButton.setAttribute("aria-label", "現在地へ移動");
  }
  function startGpsWatch() {
    if (watching) return true;
    gpsPermissionDenied = false;
    gpsFilter.reset();
    progressMonitor = NaviNavigation.createProgressMonitor();
    const safeModeMap = !graph.region && NaviMapLibre.isReady();
    safeModeFirstGpsFixPending = safeModeMap;
    if (safeModeMap) NaviMapLibre.resetUserInteraction();
    watching = NaviGPS.start(handleGpsPosition, error => {
      recordGpsDiagnosticError(error);
      if (Number(error && error.code) === 1) {
        gpsPermissionDenied = true;
        status("位置情報が許可されていません");
      } else {
        status("GPSエラー: " + (error && error.message ? error.message : "測位に失敗しました"));
      }
    });
    refreshGpsPermissionDiagnostic();
    updateGpsControls();
    if (watching) status("GPS測位を開始しました。位置情報の許可が必要です");
    else if (!gpsPermissionDenied) status("GPSを開始できませんでした");
    return watching;
  }
  function stopGpsWatch(announce = true) {
    NaviGPS.stop();
    watching = false;
    safeModeFirstGpsFixPending = false;
    gpsFilter.reset();
    progressMonitor = NaviNavigation.createProgressMonitor();
    updateGpsControls();
    if (announce) status("GPSを停止しました");
  }
  function handleGpsPosition(raw){
    const filtered=gpsFilter.push(raw);
    recordGpsDiagnostic(raw, filtered);
  }
'''
PERMISSION = '''      if (permission && typeof permission.addEventListener === "function")
        permission.addEventListener("change", () => {
          gpsDiagnosticState.permission = ["granted", "prompt", "denied"].includes(permission.state)
            ? permission.state : "prompt";
          publishGpsProbeState();
        });'''

class GpsErrorRecoveryPatchTests(unittest.TestCase):
    def test_permission_denial_stops_watch_and_resets_ui_state(self):
        patched = patch_app(APP)
        self.assertIn("gpsPermissionDenied = true;", patched)
        self.assertIn("NaviGPS.stop();", patched)
        self.assertIn("watching = false;", patched)
        self.assertIn("safeModeFirstGpsFixPending = false;", patched)
        self.assertIn('GPS停止中 · 位置情報が許可されていません', patched)

    def test_timeout_and_unavailable_are_retryable_not_false_stopped(self):
        patched = patch_app(APP)
        self.assertIn('gpsRecovering = !!watching;', patched)
        self.assertIn('watching ? (gpsRecovering ? "GPS再取得中" : "GPS測位中")', patched)
        self.assertIn("GPS測位がタイムアウトしました。測位を再試行しています", patched)
        self.assertIn("GPS位置を取得できません。測位を再試行しています", patched)

    def test_recovery_clears_on_next_gps_callback_and_explicit_stop(self):
        patched = patch_app(APP)
        self.assertIn("if (gpsRecovering) { gpsRecovering = false; updateGpsControls(); }", patched)
        self.assertIn("gpsRecovering = false;\n    gpsPermissionDenied = false;", patched)

    def test_permission_api_denied_transition_calls_same_recovery_path(self):
        patched = patch_app(APP.replace(PERMISSION, PERMISSION))
        self.assertIn('if (permission.state === "denied" && watching) handleGpsWatchError({ code: 1 });', patched)

    def test_patch_is_idempotent(self):
        patched = patch_app(APP)
        self.assertEqual(patch_app(patched), patched)

    def test_unknown_source_fails_closed(self):
        with self.assertRaises(ValueError):
            patch_app("function startGpsWatch() {}")

if __name__ == "__main__":
    unittest.main()
