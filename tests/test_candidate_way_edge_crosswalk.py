from __future__ import annotations

import gzip
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tools" / "audit_candidate_way_edge_presence.go"


def valid_report() -> dict:
    return {
        "region": "chiba",
        "directedEdges": 4,
        "dataSnapshot": {
            "mode": "fresh-geofabrik-source-build",
            "sourcePbf": "kanto-261217.osm.pbf",
            "sourcePbfDate": "2026-12-17",
            "freshSourceBuild": True,
        },
        "highwayClassAccounting": {
            "regionalWayCandidateAudit": {
                "scope": "regional_bbox_retained_ways_only",
                "selectionRulesVersion": "v1",
                "sampleLimitPerHighway": 1000,
                "candidateWaysByHighway": {"planned": 2, "track": 3},
                "truncatedSampleCountsByHighway": {"track": 1},
                "sampledWaysByHighway": {
                    "planned": [
                        {"wayId": "p1", "highway": "planned", "reasonCodes": ["not_yet_built_highway_review"]},
                        {"wayId": "p2", "highway": "planned", "reasonCodes": ["not_yet_built_highway_review"]},
                    ],
                    "track": [
                        {"wayId": "t1", "highway": "track", "reasonCodes": ["nonsealed_surface_review"]},
                        {"wayId": "t2", "highway": "track", "reasonCodes": ["tracktype_grade3_plus_review"]},
                    ],
                },
            }
        },
    }


def valid_routing() -> dict:
    return {
        "schemaVersion": 3,
        "metadata": {"source": "fixture"},
        "nodes": {"a": {"lon": 139.0, "lat": 35.0}},
        "edges": [
            {"from": "a", "to": "b", "way_id": "p1", "highway": "planned", "speed": 25},
            {"from": "b", "to": "c", "way_id": "p1", "highway": "planned", "speed": 25},
            {"from": "c", "to": "d", "way_id": "t1", "highway": "track", "speed": 25},
            {"from": "d", "to": "e", "way_id": "other", "highway": "residential", "speed": 25},
        ],
    }


class CandidateWayEdgeCrosswalkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        go = shutil.which("go")
        if not go:
            raise unittest.SkipTest("Go compiler is not installed")
        cls.temp = tempfile.TemporaryDirectory()
        cls.binary = Path(cls.temp.name) / "candidate-edge-crosswalk"
        build = subprocess.run(
            [go, "build", "-o", str(cls.binary), str(SOURCE)],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        if build.returncode != 0:
            raise AssertionError("Go crosswalk tool failed to compile:\n" + build.stdout + build.stderr)

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "temp"):
            cls.temp.cleanup()

    def invoke(self, report: dict, routing: dict | bytes, *, corrupt_gzip: bool = False):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            report_path = temp / "build-report.json"
            routing_path = temp / "routing.json.gz"
            output_path = temp / "crosswalk.json"
            report_path.write_text(json.dumps(report), encoding="utf-8")
            if isinstance(routing, bytes):
                routing_path.write_bytes(routing)
            else:
                with gzip.open(routing_path, "wb") as stream:
                    stream.write(json.dumps(routing).encode("utf-8"))
                if corrupt_gzip:
                    data = routing_path.read_bytes()
                    routing_path.write_bytes(data[:-4] + b"BAD!")
            result = subprocess.run(
                [
                    str(self.binary),
                    "--build-report", str(report_path),
                    "--routing", str(routing_path),
                    "--out", str(output_path),
                ],
                cwd=ROOT,
                text=True,
                capture_output=True,
                check=False,
            )
            if result.returncode == 0:
                return result, json.loads(output_path.read_text(encoding="utf-8"))
            return result, None

    def test_counts_provenance_and_truncated_samples(self):
        completed, report = self.invoke(valid_report(), valid_routing())
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertTrue(report["freshSourceBuild"])
        self.assertEqual(report["sourcePbf"], "kanto-261217.osm.pbf")
        self.assertEqual(report["routingDirectedEdgesExpected"], 4)
        self.assertEqual(report["routingDirectedEdgesScanned"], 4)
        self.assertEqual(report["candidateWaysInAuditTotal"], 5)
        self.assertEqual(report["candidateSampleCount"], 4)
        self.assertEqual(report["candidateMatchedWayCount"], 2)
        self.assertEqual(report["candidateAbsentWayCount"], 2)
        planned = report["crosswalkByAuditHighway"]["planned"]
        self.assertEqual(planned["candidateWaysInAudit"], 2)
        self.assertEqual(planned["candidateSampleWays"], 2)
        self.assertEqual(planned["presentInRoutingEdges"], 1)
        self.assertEqual(planned["absentFromRoutingEdges"], 1)
        self.assertEqual(planned["directedEdgeCount"], 2)
        track = report["crosswalkByAuditHighway"]["track"]
        self.assertEqual(track["candidateWaysInAudit"], 3)
        self.assertEqual(track["candidateSampleWays"], 2)
        self.assertEqual(track["presentInRoutingEdges"], 1)
        self.assertEqual(track["absentFromRoutingEdges"], 1)
        self.assertEqual(report["truncatedSampleCountsByHighway"]["track"], 1)
        self.assertEqual(report["absentCandidateWayIdsByHighway"]["planned"], ["p2"])
        self.assertEqual(len(report["matchedCandidateWayDetails"]), 2)

    def test_explicit_reused_source_is_preserved_as_not_fresh(self):
        report = valid_report()
        report["dataSnapshot"]["freshSourceBuild"] = False
        completed, output = self.invoke(report, valid_routing())
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertFalse(output["freshSourceBuild"])

    def test_missing_freshness_fails_closed(self):
        report = valid_report()
        del report["dataSnapshot"]["freshSourceBuild"]
        completed, output = self.invoke(report, valid_routing())
        self.assertNotEqual(completed.returncode, 0)
        self.assertIsNone(output)
        self.assertIn("must explicitly declare", completed.stderr)

    def test_wrong_audit_scope_fails_closed(self):
        report = valid_report()
        report["highwayClassAccounting"]["regionalWayCandidateAudit"]["scope"] = "source_pbf_only"
        completed, _ = self.invoke(report, valid_routing())
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("unexpected way-candidate audit scope", completed.stderr)

    def test_duplicate_sampled_way_id_fails_closed(self):
        report = valid_report()
        report["highwayClassAccounting"]["regionalWayCandidateAudit"]["sampledWaysByHighway"]["track"][1]["wayId"] = "p1"
        completed, _ = self.invoke(report, valid_routing())
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("duplicate sampled OSM way ID", completed.stderr)

    def test_edge_count_mismatch_fails_closed(self):
        report = valid_report()
        report["directedEdges"] = 5
        completed, _ = self.invoke(report, valid_routing())
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("routing edge count mismatch", completed.stderr)

    def test_missing_edges_array_fails_closed(self):
        completed, _ = self.invoke(valid_report(), {"schemaVersion": 3, "nodes": {}, "metadata": {}})
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("no edges array", completed.stderr)

    def test_corrupt_gzip_trailer_fails_closed(self):
        completed, _ = self.invoke(valid_report(), valid_routing(), corrupt_gzip=True)
        self.assertNotEqual(completed.returncode, 0)

    def test_invalid_gzip_fails_closed(self):
        completed, _ = self.invoke(valid_report(), b"not-gzip")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("open routing gzip", completed.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
