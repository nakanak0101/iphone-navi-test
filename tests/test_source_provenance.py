from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from record_source_provenance import extract_source, record_provenance


class SourceProvenanceTests(unittest.TestCase):
    def test_extracts_exact_dated_geofabrik_source_url(self):
        log = (
            "2026-12-15T22:45:25Z Geofabrik Kanto download pinned to dated asset URL: "
            "https://download.geofabrik.de/asia/japan/kanto/kanto-261214.osm.pbf\n"
        )
        self.assertEqual(extract_source(log), {
            "sourcePbf": "kanto-261214.osm.pbf",
            "sourcePbfDate": "2026-12-14",
            "sourcePbfUrl": "https://download.geofabrik.de/asia/japan/kanto/kanto-261214.osm.pbf",
        })

    def test_uses_final_official_pin_after_wrapper_regression_test(self):
        log = (
            "Geofabrik Kanto download pinned to dated asset URL: "
            "https://download.geofabrik.de/asia/japan/kanto-261215.osm.pbf\n"
            "PASS: Geofabrik latest URL is pinned to a dated asset\n"
            "Geofabrik Kanto download pinned to dated asset URL: http://127.0.0.1:1234/kanto-20261215.osm.pbf\n"
            "PASS: local transfer resume test\n"
            "Geofabrik Kanto download pinned to dated asset URL: "
            "https://download.geofabrik.de/asia/japan/kanto/kanto-261214.osm.pbf\n"
        )
        self.assertEqual(extract_source(log)["sourcePbf"], "kanto-261214.osm.pbf")

    def test_records_fresh_provenance_in_chiba_build_report(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            log = root / "build.log"
            report = root / "build-report.json"
            log.write_text(
                "Geofabrik Kanto download pinned to dated asset URL: "
                "https://download.geofabrik.de/asia/japan/kanto/kanto-261214.osm.pbf\n",
                encoding="utf-8"
            )
            report.write_text(json.dumps({"region": "chiba", "nodes": 100}), encoding="utf-8")
            result = record_provenance(log, report)
            saved = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(result["sourcePbfDate"], "2026-12-14")
            self.assertTrue(saved["dataSnapshot"]["freshSourceBuild"])
            self.assertEqual(saved["nodes"], 100)

    def test_refuses_to_overwrite_reused_fixture_provenance(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            log = root / "build.log"
            report = root / "build-report.json"
            log.write_text(
                "Geofabrik Kanto download pinned to dated asset URL: "
                "https://download.geofabrik.de/asia/japan/kanto/kanto-261214.osm.pbf",
                encoding="utf-8"
            )
            existing = {"region": "chiba", "dataSnapshot": {
                "mode": "reused-verified-build-artifact", "freshSourceBuild": False
            }}
            report.write_text(json.dumps(existing), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "reused fixture"):
                record_provenance(log, report)

    def test_fails_closed_when_no_source_pin_is_recorded(self):
        with self.assertRaisesRegex(ValueError, "No dated Geofabrik"):
            extract_source("curl succeeded but no provenance line was written")

    def test_rejects_malformed_calendar_date(self):
        with self.assertRaisesRegex(ValueError, "Invalid PBF date"):
            extract_source(
                "Geofabrik Kanto download pinned to dated asset URL: "
                "https://download.geofabrik.de/asia/japan/kanto/kanto-261332.osm.pbf"
            )


if __name__ == "__main__":
    unittest.main()
