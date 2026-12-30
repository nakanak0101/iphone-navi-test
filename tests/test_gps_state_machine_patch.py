from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apply_gps_state_machine import patch_app, patch_diagnostics

BASE_APP = '''  let safeModeFirstGpsFixPending = false, gpsPermissionDenied = false;
  const gpsDiagnosticState = {
    callbacks: 0, accepted: 0, rejected: 0, lastAgeMs: null, accuracyM: null,
    lastErrorCode: null, permission: "prompt", branch: "none"
  };
  function publishGpsProbeState() {
    ["callbacks", "accepted", "rejected", "lastAgeMs", "accuracyM",
      "lastErrorCode", "permission", "branch"]) setGpsProbe(key, gpsDiagnosticState[key]);
  }
  async function refreshGpsPermissionDiagnostic() {
    try { return await navigator.permissions.query({name:"geolocation"}); } catch (_) {}
  }
  function refreshBootProbe(startupKind) {}
  function updateGpsControls() {}
  function handleGpsPosition(raw){
    const filtered=gpsFilter.push(raw);
    recordGpsDiagnostic(raw, filtered);
  }
'''

BASE_DIAGNOSTICS = '''const schemas = {
  gps: {
      branch: ["region", "maplibre", "legacy", "none"]
  }
};
const defaults = {
  gps: { callbacks: 0, accepted: 0, rejected: 0, lastAgeMs: null,
      accuracyM: null, accepted: 0, rejected: 0,\n      lastErrorCode: null, permission: "prompt", branch: "none" },
};
function render(s) {
  const lines = [
        " · branch=" + s.gps.branch,
  ];
  return lines.join("");
}
'''

class GpsStateMachinePatchTests(unittest.TestCase):
    def test_app_has_explicit_states_permissions_watchdog_and_user_intent(self):
        patched = patch_app(BASE_APP)
        for token in (
            '["idle", "requesting", "active", "waiting-signal", "denied", "error"]',
            "userWantsGps", "GPS_PERMISSION_GUIDANCE",
            "function handleGpsWatchError(error)",
            'NaviGPS.start(handleGpsPosition, handleGpsWatchError)',
            "GPS_WATCHDOG_STALE_MS = 20000",
            "GPS_WATCHDOG_RESTART_LIMIT_MS = 30000",
            "function handleGpsVisibilityChange()",
            "GPS測位を要求しました（許可待ち）",
            "GPS信号を待っています",
            "permission.addEventListener"
        ):
            self.assertIn(token, patched)
        self.assertEqual(patch_app(patched), patched)

    def test_unknown_partial_patch_fails_closed(self):
        with self.assertRaises(ValueError):
            patch_app(BASE_APP.replace("function updateGpsControls()", "function handleGpsWatchError(error) {} function updateGpsControls()"))

    def test_diagnostics_allow_only_enum_state(self):
        patched = patch_diagnostics(BASE_DIAGNOSTICS)
        self.assertIn('state: ["idle", "requesting", "active", "waiting-signal", "denied", "error"]', patched)
        self.assertIn('state: "idle"', patched)
        self.assertIn('" · branch=" + s.gps.branch + " · state=" + s.gps.state', patched)
        self.assertEqual(patch_diagnostics(patched), patched)

if __name__ == "__main__":
    unittest.main(verbosity=2)
