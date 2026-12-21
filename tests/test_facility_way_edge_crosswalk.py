import gzip
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tools" / "audit_facility_way_edge_presence.go"


def report():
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
            "regionalFacilityAdjacencyAudit": {
                "scope": "regional_bbox_retained_ways_only",
                "featureWaysByHighway": {"rest_area": 1, "services": 1},
                "facilitySampleCount": 2,
                "sampleLimitPerFacility": 50,
                "facilities": [
                    {
                        "facilityWayId": "f1",
                        "highway": "rest_area",
                        "name": "Test PA",
                        "sharedNodeRoadWayCount": 2,
                        "sampledRoadWays": [
                            {
                                "roadWayId": "r1",
                                "highway": "motorway_link",
                                "serviceSubtype": "(missing)",
                                "onewayDirection": "forward",
                                "endpointNodeIds": ["n1", "n2"],
                                "selectedAccess": {
                                    "key": "motorcar",
                                    "value": "designated",
                                    "currentHelperDecision": "allowed_by_current_helper",
                                },
                                "sharedNodeIds": ["n1"],
                                "sharedNodeCount": 1,
                                "sharedAtRoadEndpoint": True,
                            },
                            {
                                "roadWayId": "r2",
                                "highway": "service",
                                "serviceSubtype": "parking_aisle",
                                "onewayDirection": "both",
                                "endpointNodeIds": ["n3", "n4"],
                                "selectedAccess": {
                                    "key": "(none)",
                                    "value": "(missing)",
                                    "currentHelperDecision": "allowed_no_explicit_access",
                                },
                                "sharedNodeIds": ["n3"],
                                "sharedNodeCount": 1,
                                "sharedAtRoadEndpoint": True,
                            },
                        ],
                    },
                    {
                        "facilityWayId": "f2",
                        "highway": "services",
                        "name": "Test SA",
                        "sharedNodeRoadWayCount": 1,
                        "sampledRoadWays": [
                            {
                                "roadWayId": "r3",
                                "highway": "track",
                                "serviceSubtype": "(missing)",
                                "onewayDirection": "both",
                                "endpointNodeIds": ["n5", "n6"],
                                "selectedAccess": {
                                    "key": "(none)",
                                    "value": "(missing)",
                                    "currentHelperDecision": "allowed_no_explicit_access",
                                },
                                "sharedNodeIds": ["n6"],
                                "sharedNodeCount": 1,
                                "sharedAtRoadEndpoint": False,
                            }
                        ],
                    },
                ],
            }
        },
    }


def routing():
    return {
        "schemaVersion": 3,
        "metadata": {},
        "nodes": {},
        "edges": [
            {"from": "n1", "to": "m1", "way_id": "r1", "highway": "motorway_link", "speed": 45},
            {"from": "m1", "to": "n2", "way_id": "r1", "highway": "motorway_link", "speed": 45},
            {"from": "n3", "to": "n4", "way_id": "r2", "highway": "service", "speed": 15},
            {"from": "n5", "to": "n6", "way_id": "r3", "highway": "track", "speed": 25},
        ],
    }


class FacilityWayEdgeCrosswalkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("go"):
            raise unittest.SkipTest("Go compiler unavailable")
        cls.temp = tempfile.TemporaryDirectory()
        cls.binary = Path(cls.temp.name) / "facility-crosswalk"
        built = subprocess.run(
            ["go", "build", "-o", str(cls.binary), str(SOURCE)],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        if built.returncode:
            raise AssertionError(built.stdout + built.stderr)

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "temp"):
            cls.temp.cleanup()

    def invoke(self, build_report, route_data, corrupt=False):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            build_path = temp / "build-report.json"
            routing_path = temp / "routing.json.gz"
            output_path = temp / "crosswalk.json"
            build_path.write_text(json.dumps(build_report), encoding="utf-8")
            with gzip.open(routing_path, "wb") as stream:
                stream.write(json.dumps(route_data).encode("utf-8"))
            if corrupt:
                data = routing_path.read_bytes()
                routing_path.write_bytes(data[:-4] + b"BAD!")
            completed = subprocess.run(
                [
                    str(self.binary),
                    "--build-report",
                    str(build_path),
                    "--out",
                    str(output_path),
                    str(routing_path),
                ],
                cwd=ROOT,
                text=True,
                capture_output=True,
                check=False,
            )
            result = json.loads(output_path.read_text(encoding="utf-8")) if completed.returncode == 0 else None
            return completed, result

    def test_crosswalk_counts_and_evidence_separation(self):
        completed, result = self.invoke(report(), routing())
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertTrue(result["freshSourceBuild"])
        self.assertEqual(result["sourcePbf"], "kanto-261217.osm.pbf")
        self.assertEqual(result["facilityFeatureWayCount"], 2)
        self.assertEqual(result["sharedRoadWayPairs"], 3)
        self.assertEqual(result["matchedSharedRoadWayPairs"], 3)
        self.assertEqual(result["absentSharedRoadWayPairs"], 0)
        self.assertEqual(result["routingDirectedEdgesScanned"], 4)
        self.assertEqual(sum(x["directedEdges"] for x in result["matchedRoadWayDetails"]), 4)
        self.assertEqual(result["sharedRoadWayPairsByFacilityHighway"]["rest_area"]["directedEdgeCount"], 3)
        self.assertEqual(result["sharedRoadWayPairsByFacilityHighway"]["services"]["directedEdgeCount"], 1)
        self.assertIn("not route selection", result["interpretation"])

    def test_absent_shared_way_is_reported(self):
        build = report()
        build["directedEdges"] = 2
        route = routing()
        route["edges"] = [edge for edge in route["edges"] if edge["way_id"] != "r2" and edge["way_id"] != "r3"]
        completed, result = self.invoke(build, route)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(result["absentSharedRoadWayPairs"], 2)
        self.assertEqual({x["roadWayId"] for x in result["absentRoadWayDetails"]}, {"r2", "r3"})

    def test_truncated_samples_are_reported_separately(self):
        build = report()
        audit = build["highwayClassAccounting"]["regionalFacilityAdjacencyAudit"]
        audit["sampleLimitPerFacility"] = 1
        facility = audit["facilities"][0]
        facility["truncatedRoadWaySamples"] = 1
        facility["sampledRoadWays"] = facility["sampledRoadWays"][:1]
        facility["sharedNodeRoadWayCount"] = 2
        completed, result = self.invoke(build, routing())
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(result["truncatedFacilityCount"], 1)
        self.assertEqual(result["truncatedRoadWaySamples"], 1)
        self.assertEqual(result["truncatedRoadWaysByFacility"], {"f1": 1})
        self.assertEqual(result["sharedRoadWayPairs"], 3)
        self.assertEqual(result["matchedSharedRoadWayPairs"], 2)

    def test_same_road_way_on_different_facilities_is_valid(self):
        build = report()
        facilities = build["highwayClassAccounting"]["regionalFacilityAdjacencyAudit"]["facilities"]
        copy = dict(facilities[1]["sampledRoadWays"][0])
        copy["roadWayId"] = "r1"
        facilities[1]["sampledRoadWays"].append(copy)
        facilities[1]["sharedNodeRoadWayCount"] = 2
        build["directedEdges"] = 4
        completed, result = self.invoke(build, routing())
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(result["sharedRoadWayPairs"], 4)
        self.assertEqual(result["matchedSharedRoadWayPairs"], 4)

    def test_fresh_source_is_required(self):
        build = report()
        build["dataSnapshot"]["freshSourceBuild"] = False
        completed, result = self.invoke(build, routing())
        self.assertNotEqual(completed.returncode, 0)
        self.assertIsNone(result)

    def test_exact_pbf_provenance_is_required(self):
        build = report()
        build["dataSnapshot"]["sourcePbfDate"] = "2026-12-18"
        completed, result = self.invoke(build, routing())
        self.assertNotEqual(completed.returncode, 0)
        self.assertIsNone(result)

    def test_wrong_audit_scope_fails_closed(self):
        build = report()
        build["highwayClassAccounting"]["regionalFacilityAdjacencyAudit"]["scope"] = "source_pbf_only"
        completed, result = self.invoke(build, routing())
        self.assertNotEqual(completed.returncode, 0)
        self.assertIsNone(result)

    def test_count_sample_mismatch_fails_closed(self):
        build = report()
        build["highwayClassAccounting"]["regionalFacilityAdjacencyAudit"]["facilities"][0]["sharedNodeRoadWayCount"] = 99
        completed, result = self.invoke(build, routing())
        self.assertNotEqual(completed.returncode, 0)
        self.assertIsNone(result)

    def test_duplicate_pair_within_facility_fails_closed(self):
        build = report()
        facility = build["highwayClassAccounting"]["regionalFacilityAdjacencyAudit"]["facilities"][0]
        facility["sampledRoadWays"].append(dict(facility["sampledRoadWays"][0]))
        facility["sharedNodeRoadWayCount"] = 3
        completed, result = self.invoke(build, routing())
        self.assertNotEqual(completed.returncode, 0)
        self.assertIsNone(result)

    def test_edge_count_mismatch_fails_closed(self):
        build = report()
        build["directedEdges"] = 5
        completed, result = self.invoke(build, routing())
        self.assertNotEqual(completed.returncode, 0)
        self.assertIsNone(result)

    def test_missing_edges_array_fails_closed(self):
        completed, result = self.invoke(report(), {"schemaVersion": 3, "nodes": {}, "metadata": {}})
        self.assertNotEqual(completed.returncode, 0)
        self.assertIsNone(result)

    def test_invalid_gzip_fails_closed(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            build_path = temp / "build-report.json"
            routing_path = temp / "routing.json.gz"
            output_path = temp / "out.json"
            build_path.write_text(json.dumps(report()), encoding="utf-8")
            routing_path.write_bytes(b"not-gzip")
            completed = subprocess.run(
                [str(self.binary), "--build-report", str(build_path), "--out", str(output_path), str(routing_path)],
                cwd=ROOT,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(completed.returncode, 0)

    def test_corrupt_gzip_trailer_fails_closed(self):
        completed, result = self.invoke(report(), routing(), corrupt=True)
        self.assertNotEqual(completed.returncode, 0)
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main(verbosity=2)
