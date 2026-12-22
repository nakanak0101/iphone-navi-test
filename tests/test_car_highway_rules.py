#!/usr/bin/env python3
"""Run: python tests/test_car_highway_rules.py <pristine V1.6.1 source tree>"""
import hashlib, os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent / "tools"
sys.path.insert(0, str(TOOLS))
from car_highway_rules import classify_highway, is_car_routable_highway

APP_DIR = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else None

class Rules(unittest.TestCase):
    def test_real_car_roads_are_kept(self):
        for value in ("motorway", "trunk", "primary", "secondary", "tertiary", "unclassified",
                      "residential", "living_street", "service", "road", "motorway_link", "trunk_link",
                      "primary_link", "secondary_link", "tertiary_link", "unclassified_link",
                      "residential_link", "rest_area", "services"):
            self.assertTrue(is_car_routable_highway({"highway": value}), value)

    def test_non_car_values_seen_in_run138_are_rejected(self):
        for value in ("raceway", "corridor", "platform", "bus_stop", "elevator", "planned",
                      "yes", "crossing", "busway"):
            self.assertFalse(is_car_routable_highway({"highway": value}), value)

    def test_old_deny_list_values_and_unknown_values_fail_closed(self):
        for value in ("footway", "path", "cycleway", "bridleway", "steps", "pedestrian",
                      "construction", "proposed", "escape", "bus_guideway", "future_unknown"):
            self.assertFalse(is_car_routable_highway({"highway": value}), value)
        self.assertEqual(classify_highway({}), "missing")
        self.assertEqual(classify_highway({"highway": "platform"}), "not-car:platform")

    def test_track_policies_are_explicit_and_default_all(self):
        plain = {"highway": "track"}
        self.assertTrue(is_car_routable_highway(plain, "all"))
        self.assertFalse(is_car_routable_highway(plain, "none"))
        self.assertFalse(is_car_routable_highway(plain, "paved_or_good"))
        self.assertTrue(is_car_routable_highway({**plain, "tracktype": "grade2"}, "paved_or_good"))
        self.assertFalse(is_car_routable_highway({**plain, "tracktype": "grade5"}, "paved_or_good"))
        self.assertTrue(is_car_routable_highway({**plain, "surface": "asphalt"}, "paved_or_good"))
        self.assertTrue(is_car_routable_highway({**plain, "motor_vehicle": "yes"}, "paved_or_good"))
        os.environ.pop("NAVI_TRACK_POLICY", None)
        self.assertTrue(is_car_routable_highway(plain))
        os.environ["NAVI_TRACK_POLICY"] = "none"
        self.assertFalse(is_car_routable_highway(plain))
        os.environ.pop("NAVI_TRACK_POLICY", None)

class Patcher(unittest.TestCase):
    @unittest.skipUnless(APP_DIR, "pass pristine app source tree")
    def test_source_patch_is_idempotent_and_preserves_other_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "app"
            shutil.copytree(APP_DIR, work)
            target = work / "tools" / "routing_rules.py"
            original = target.read_bytes()
            run = lambda: subprocess.run([sys.executable, str(TOOLS / "apply_highway_allowlist_patch.py"), str(work)], capture_output=True, text=True)
            self.assertEqual(run().returncode, 0)
            first = target.read_bytes()
            self.assertNotEqual(first, original)
            self.assertEqual(run().returncode, 0)
            self.assertEqual(target.read_bytes(), first)
            code = ("import sys;sys.path.insert(0,'tools');from routing_rules import compile_way_segments as c;"
                    "co=[(1,139.0,35.0),(2,139.01,35.0)];ok=lambda *_:True;"
                    "print(len(c('1',{'highway':'residential'},co,ok)[1]),"
                    "len(c('2',{'highway':'platform'},co,ok)[1]),"
                    "len(c('3',{'highway':'raceway'},co,ok)[1]),"
                    "len(c('4',{'highway':'footway'},co,ok)[1]))")
            result = subprocess.run([sys.executable, "-c", code], cwd=work, capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.split(), ["2", "0", "0", "0"])
            legacy = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "routing_rules_test.py"], cwd=work, capture_output=True, text=True)
            self.assertEqual(legacy.returncode, 0, legacy.stderr)

    @unittest.skipUnless(APP_DIR, "pass pristine app source tree")
    def test_unknown_layout_fails_without_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            broken = Path(tmp) / "app"
            (broken / "tools").mkdir(parents=True)
            target = broken / "tools" / "routing_rules.py"
            target.write_text("x = 1\n")
            result = subprocess.run([sys.executable, str(TOOLS / "apply_highway_allowlist_patch.py"), str(broken)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(target.read_text(), "x = 1\n")
            self.assertFalse((broken / "tools" / "car_highway_rules.py").exists())

if __name__ == "__main__":
    unittest.main(verbosity=2)
