from __future__ import annotations
import gzip
import importlib.util
import json
import struct
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILDER_PATH = ROOT / "tools" / "build_csr_binary.py"
SPEC = importlib.util.spec_from_file_location("build_csr_binary", BUILDER_PATH)
BUILDER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BUILDER)


def edge(source, target, km, speed, way, *, bridge="no", tunnel="no", toll=False,
         oneway=False, layer="0", name="fixture road", highway="residential"):
    return {
        "from": str(source), "to": str(target), "km": km, "speed": speed,
        "highway": highway, "name": name, "way_id": str(way),
        "oneway": oneway, "bridge": bridge, "tunnel": tunnel, "layer": str(layer), "toll": toll,
    }


def fixture():
    return {
        "schemaVersion": 3,
        "region": "tiny",
        "nodes": {
            "100": {"lon": 139.0, "lat": 35.0},
            "200": {"lon": 139.001, "lat": 35.0},
            "300": {"lon": 139.002, "lat": 35.0},
        },
        "edges": [
            edge(100, 200, 1.0, 40.0, 10, bridge="yes"),
            edge(200, 100, 1.0, 40.0, 10, bridge="yes"),
            edge(200, 300, 1.0, 30.0, 20, toll=True),
            edge(200, 300, 2.0, 48.2802, 30, tunnel="yes"),
        ],
        "turnRestrictions": [
            {"fromWay": "10", "toWay": "20", "viaNode": "200", "kind": "no", "restriction": "no_left_turn"},
            {"fromWay": "10", "toWay": "10", "viaNode": "200", "kind": "no", "restriction": "no_u_turn"},
            {"fromWay": "10", "toWay": "999", "viaNode": "200", "kind": "no", "restriction": "no_right_turn"},
            {"fromWay": "999", "toWay": "20", "viaNode": "200", "kind": "no", "restriction": "no_right_turn"},
            {"fromWay": "10", "toWay": "20", "viaNode": "999", "kind": "no", "restriction": "no_right_turn"},
        ],
    }


class CsrBinaryBuilderTests(unittest.TestCase):
    def test_gzip_input_builds_deterministic_sections_and_sparse_restrictions(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "fixture.json.gz"
            output = root / "fixture.csr"
            payload = json.dumps(fixture(), separators=(",", ":")).encode("utf-8")
            with gzip.open(source, "wb") as stream:
                stream.write(payload)
            report = BUILDER.build_csr_binary(
                source, output, expected_nodes=3, expected_edges=4, expected_turn_relations=5
            )
            self.assertEqual(report["region"], "tiny")
            self.assertEqual(report["nodes"], 3)
            self.assertEqual(report["directedEdges"], 4)
            self.assertEqual(report["ways"], 4)
            self.assertEqual(report["turnRowsCompiled"], 2)
            self.assertEqual(report["turnRelationsSkipped"], 3)
            self.assertEqual(report["turnRelationsSkippedByReason"], {
                "viaNodeMissing": 1, "fromWayMissing": 1, "toWayMissing": 1
            })
            self.assertEqual(report["restrictedViaNodes"], 1)
            self.assertEqual(report["sha256"], BUILDER.sha256_file(output))
            self.assertEqual(report["fileBytes"], output.stat().st_size)
            manifest = json.loads(output.with_suffix(".csr.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["sha256"], report["sha256"])
            self.assertEqual(manifest["sourceSha256"], BUILDER.sha256_file(source))
            data = output.read_bytes()
            header = BUILDER.HEADER_BASE.unpack(data[:BUILDER.HEADER_BASE.size])
            self.assertEqual(header[0], b"NAVICSR1")
            self.assertEqual(header[3], 536)
            self.assertEqual(header[5:11], (3, 4, 1, 2, 4, 29))
            descriptors = [
                struct.unpack_from("<QQ", data, 68 + index * 16)
                for index in range(29)
            ]

            def section(index, fmt, count):
                offset, byte_length = descriptors[index]
                self.assertEqual(byte_length, struct.calcsize("<" + fmt) * count)
                return list(struct.unpack_from("<" + fmt * count, data, offset))

            self.assertEqual(section(2, "I", 4), [0, 1, 4, 4])
            self.assertEqual(section(3, "I", 4), [1, 0, 2, 2])
            self.assertEqual(section(6, "H", 4), [2, 2, 1, 4])
            self.assertEqual(section(7, "I", 4), [1, 1, 2, 3])
            self.assertEqual(section(8, "I", 1), [1])
            self.assertEqual(section(9, "I", 2), [0, 2])
            self.assertEqual(section(12, "B", 2), [0, 0])
            self.assertEqual(section(13, "B", 2), [0, 1])
            self.assertAlmostEqual(section(5, "f", 4)[3], 48.2802, places=4)

            # NAVICSR1 1.1 appends way metadata, a unique UTF-8 string table,
            # 0.005-degree cell-to-edge CSR and quantized-cost heuristic bounds.
            self.assertEqual(section(14, "Q", 4), [0, 10, 20, 30])
            self.assertEqual(section(15, "I", 4), [0, 1, 1, 1])
            self.assertEqual(section(16, "I", 4), [0, 2, 2, 2])
            self.assertEqual(section(17, "I", 4), [0, 3, 4, 4])
            self.assertEqual(section(18, "I", 4), [0, 4, 4, 3])
            self.assertEqual(section(19, "h", 4), [0, 0, 0, 0])
            self.assertEqual(section(20, "B", 4), [0, 0, 1, 0])
            self.assertEqual(section(21, "B", 4), [0, 0, 0, 0])
            self.assertEqual(section(22, "I", 6), [0, 0, 12, 23, 26, 28])
            string_offset, string_size = descriptors[23]
            self.assertEqual(data[string_offset:string_offset + string_size].decode("utf-8"),
                             "fixture roadresidentialyesno")
            self.assertEqual(section(24, "i", 1), [27800])
            self.assertEqual(section(25, "i", 1), [7000])
            self.assertEqual(section(26, "I", 2), [0, 4])
            self.assertEqual(section(27, "I", 4), [0, 1, 2, 3])
            heuristic = section(28, "d", 2)
            self.assertGreater(heuristic[0], 0)
            self.assertGreater(heuristic[1], 0)
            # Recompute the bounds from E7 coordinates and Float32 payload
            # values, which is the exact quantized graph the runtime will route.
            lon = section(0, "i", 3)
            lat = section(1, "i", 3)
            offsets = section(2, "I", 4)
            targets = section(3, "I", 4)
            lengths = section(4, "f", 4)
            speeds = section(5, "f", 4)
            ratios, effective_speeds = [], []
            for source_node in range(3):
                for edge_id in range(offsets[source_node], offsets[source_node + 1]):
                    target_node = targets[edge_id]
                    geo_km = BUILDER.haversine_km(
                        lon[source_node], lat[source_node], lon[target_node], lat[target_node]
                    )
                    if geo_km > 0:
                        ratios.append(lengths[edge_id] / geo_km)
                        effective_speeds.append(
                            geo_km * max(5.0, speeds[edge_id]) / lengths[edge_id]
                        )
            self.assertAlmostEqual(heuristic[0], min(ratios) * (1.0 - 1e-6), places=10)
            self.assertAlmostEqual(heuristic[1], max(effective_speeds) * (1.0 + 1e-6), places=10)
            self.assertLessEqual(heuristic[0], min(ratios))
            self.assertGreaterEqual(heuristic[1], max(effective_speeds))
            self.assertEqual(report["uniqueStrings"], 5)
            self.assertEqual(report["spatialCells"], 1)
            self.assertEqual(report["spatialEdgeReferences"], 4)
            self.assertEqual(report["heuristicBounds"]["safetyFactor"], 1e-6)

    def test_rejects_unparsed_edge_shape_instead_of_silently_dropping_it(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "bad.json"
            output = root / "bad.csr"
            payload = fixture()
            del payload["edges"][0]["highway"]
            source.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unparsed edge records"):
                BUILDER.build_csr_binary(source, output)
            self.assertFalse(output.exists())

    def test_strict_restriction_mode_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "fixture.json.gz"
            output = root / "strict.csr"
            payload = json.dumps(fixture(), separators=(",", ":")).encode("utf-8")
            with gzip.open(source, "wb") as stream:
                stream.write(payload)
            with self.assertRaisesRegex(ValueError, "strict restriction mode rejected"):
                BUILDER.build_csr_binary(source, output, strict_restrictions=True)
            self.assertFalse(output.exists())
            self.assertFalse(output.with_suffix(".csr.json").exists())

    def test_strict_restriction_mode_accepts_fully_resolved_rules(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "resolved.json"
            output = root / "resolved.csr"
            payload = fixture()
            payload["turnRestrictions"] = payload["turnRestrictions"][:2]
            source.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
            report = BUILDER.build_csr_binary(source, output, strict_restrictions=True)
            self.assertEqual(report["turnRelationsSeen"], 2)
            self.assertEqual(report["turnRowsCompiled"], 2)
            self.assertEqual(report["turnRelationsSkipped"], 0)
            self.assertTrue(output.is_file())

    def test_strict_mode_rejects_restriction_missing_from_way(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "missing-from.json"
            output = root / "missing-from.csr"
            payload = fixture()
            del payload["turnRestrictions"][0]["fromWay"]
            source.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "strict restriction mode rejected unparsed"):
                BUILDER.build_csr_binary(source, output, strict_restrictions=True)
            self.assertFalse(output.exists())
            self.assertFalse(output.with_suffix(".csr.json").exists())

    def test_strict_mode_rejects_unsupported_restriction_kind(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "unsupported-kind.json"
            output = root / "unsupported-kind.csr"
            payload = fixture()
            payload["turnRestrictions"] = payload["turnRestrictions"][:2]
            payload["turnRestrictions"][0]["kind"] = "conditional"
            source.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "strict restriction mode rejected unparsed"):
                BUILDER.build_csr_binary(source, output, strict_restrictions=True)
            self.assertFalse(output.exists())

    def test_strict_mode_rejects_unknown_restriction_field(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "unknown-field.json"
            output = root / "unknown-field.csr"
            payload = fixture()
            payload["turnRestrictions"] = payload["turnRestrictions"][:2]
            payload["turnRestrictions"][0]["futureRulePayload"] = "opaque"
            source.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "strict restriction mode rejected unparsed"):
                BUILDER.build_csr_binary(source, output, strict_restrictions=True)
            self.assertFalse(output.exists())

    def test_strict_mode_ignores_braces_inside_json_strings(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "braces-in-string.json"
            output = root / "braces-in-string.csr"
            payload = fixture()
            payload["turnRestrictions"] = payload["turnRestrictions"][:2]
            payload["turnRestrictions"][0]["restriction"] = "no_left_turn{legacy}"
            source.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
            report = BUILDER.build_csr_binary(source, output, strict_restrictions=True)
            self.assertEqual(report["turnRelationsSeen"], 2)
            self.assertEqual(report["turnRowsCompiled"], 2)
            self.assertTrue(output.is_file())

    def test_strict_mode_rejects_non_object_turn_restriction_values(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "non-object-turn.json"
            output = root / "non-object-turn.csr"
            payload = fixture()
            payload["turnRestrictions"] = payload["turnRestrictions"][:2] + ["unsupported"]
            source.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "turnRestrictions array contains a non-object value"):
                BUILDER.build_csr_binary(source, output, strict_restrictions=True)
            self.assertFalse(output.exists())
            self.assertFalse(output.with_suffix(".csr.json").exists())

    def test_rejects_expected_count_mismatch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "fixture.json"
            output = root / "wrong-count.csr"
            source.write_text(json.dumps(fixture(), separators=(",", ":")), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "node count mismatch"):
                BUILDER.build_csr_binary(source, output, expected_nodes=4)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
