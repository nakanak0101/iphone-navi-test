import importlib.util
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).parents[1] / "tools" / "apply_safe_mode_gps_marker_patch.py"
spec = importlib.util.spec_from_file_location("safe_mode_gps_patch", MODULE_PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class SafeModeGpsPatchTests(unittest.TestCase):
    def test_corrects_maplibre_building_flag_typo_and_routes_safe_mode_gps(self):
        source = '''
let buildings3d = true;
async function loadOfflineMapOnly() {
    NaviMapLibre.setBuildingsEnabled(building3d);
}
function handleGpsPosition(raw) {
    const p = raw;
    if (graph.region) {
      if (NaviMapLibre.isReady()) NaviMapLibre.setGps(p.lon,p.lat,p.heading,p.speed);
      else NaviMap.setPosition(p);
    }else NaviMap.setPosition(p);
    $("speed").textContent=p.speed==null?"--":Math.round(p.speed*3.6);
}
'''
        patched = module.patch_app(source)
        self.assertIn("setBuildingsEnabled(buildings3d)", patched)
        self.assertIn("} else if (NaviMapLibre.isReady())", patched)
        self.assertIn("NaviMapLibre.setGps(p.lon, p.lat, p.heading, p.speed);", patched)
        self.assertNotIn("setBuildingsEnabled(building3d)", patched)

    def test_is_idempotent(self):
        source = '''
let buildings3d = true;
NaviMapLibre.setBuildingsEnabled(building3d);
function handleGpsPosition(raw) {
    const p = raw;
    if (graph.region) {
      if (NaviMapLibre.isReady()) NaviMapLibre.setGps(p.lon,p.lat,p.heading,p.speed);
      else NaviMap.setPosition(p);
    }else NaviMap.setPosition(p);
    $("speed").textContent=p.speed==null?"--":Math.round(p.speed*3.6);
}
'''
        once = module.patch_app(source)
        twice = module.patch_app(once)
        self.assertEqual(once, twice)

    def test_rejects_unrecognized_source(self):
        with self.assertRaises(ValueError):
            module.patch_app("function handleGpsPosition(raw) {}")


if __name__ == "__main__":
    unittest.main()
