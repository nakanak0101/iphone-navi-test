#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from verify_way_candidate_audit_report import build_status


def valid_audit():
    return {
        "scope": "regional_bbox_retained_ways_only",
        "candidateWaysByHighway": {"busway": 1, "track": 2},
        "sampledWaysByHighway": {"busway": [{"wayId": "1"}], "track": [{"wayId": "2"}]},
    }


class WayCandidateReportProvenanceTests(unittest.TestCase):
    def test_fresh_snapshot_requires_and_accepts_measurement(self):
        status = build_status({
            "dataSnapshot": {
                "freshSourceBuild": True,
                "sourcePbf": "kanto-261217.osm.pbf",
                "sourcePbfDate": "2026-12-17",
            },
            "highwayClassAccounting": {"regionalWayCandidateAudit": valid_audit()},
        })
        self.assertEqual(status["status"], "measured_fresh_source")
        self.assertTrue(status["measurementAvailable"])
        self.assertTrue(status["freshSourceBuild"])
        self.assertEqual(status["candidateHighwayClasses"], 2)

    def test_fresh_snapshot_missing_measurement_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "fresh source build is missing"):
            build_status({
                "dataSnapshot": {"freshSourceBuild": True},
                "highwayClassAccounting": {},
            })

    def test_reused_snapshot_missing_measurement_is_explicit_not_measured(self):
        status = build_status({
            "dataSnapshot": {
                "freshSourceBuild": False,
                "sourcePbf": "kanto-261214.osm.pbf",
                "sourcePbfDate": "2026-12-14",
                "sourceWorkflowRunId": "49574384831",
            }
        })
        self.assertEqual(status["status"], "not_measured_reused_source_snapshot")
        self.assertFalse(status["measurementAvailable"])
        self.assertFalse(status["freshSourceBuild"])
        self.assertEqual(status["candidateHighwayClasses"], 0)

    def test_reused_snapshot_with_prior_measurement_is_not_claimed_fresh(self):
        status = build_status({
            "dataSnapshot": {"freshSourceBuild": False, "sourcePbfDate": "2026-12-14"},
            "highwayClassAccounting": {"regionalWayCandidateAudit": valid_audit()},
        })
        self.assertEqual(status["status"], "measurement_present_on_reused_snapshot")
        self.assertTrue(status["measurementAvailable"])
        self.assertFalse(status["freshSourceBuild"])

    def test_unknown_provenance_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "explicit boolean"):
            build_status({"dataSnapshot": {"sourcePbf": "unknown.osm.pbf"}})

    def test_wrong_scope_is_rejected_on_fresh_snapshot(self):
        audit = valid_audit()
        audit["scope"] = "source_pbf_only"
        with self.assertRaisesRegex(ValueError, "unexpected or missing scope"):
            build_status({
                "dataSnapshot": {"freshSourceBuild": True},
                "highwayClassAccounting": {"regionalWayCandidateAudit": audit},
            })


if __name__ == "__main__":
    unittest.main(verbosity=2)
