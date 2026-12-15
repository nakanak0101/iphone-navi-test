import gzip
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from measure_mobile_payload import build_report, measure_gzip


class MobilePayloadReportTests(unittest.TestCase):
    def test_streams_all_payloads_and_reports_actual_sizes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            sample = {
                "region": "chiba",
                "nodes": 12,
                "directedEdges": 21,
                "pois": 3,
            }
            (root / "build-report.json").write_text(json.dumps(sample), encoding="utf-8")
            fixtures = {
                "chiba-routing.json.gz": b'{"schemaVersion":3,"nodes":{},"edges":[]}',
                "chiba-poi.json.gz": '[{"name":"千葉駅"}]'.encode("utf-8"),
                "chiba-addresses.json.gz": '[{"address":"千葉市"}]'.encode("utf-8"),
            }
            for name, content in fixtures.items():
                with gzip.open(root / name, "wb") as stream:
                    stream.write(content)
            (root / "chiba.pmtiles").write_bytes(b"PMTILES")

            report = build_report(root)
            self.assertEqual(report["nodes"], 12)
            self.assertEqual(report["directedEdges"], 21)
            for key, content in {
                "routing": fixtures["chiba-routing.json.gz"],
                "poi": fixtures["chiba-poi.json.gz"],
                "addresses": fixtures["chiba-addresses.json.gz"],
            }.items():
                self.assertEqual(report["payloads"][key]["decompressedBytes"], len(content))
                self.assertTrue(report["payloads"][key]["verified"])
            pmtiles = report["payloads"]["pmtiles"]
            self.assertEqual(pmtiles["compressedBytes"], 7)
            self.assertTrue(pmtiles["verified"])
            self.assertEqual(pmtiles["sha256"], "f3f9dc0c2b48b6ffdbf74c1c6ca1b5536e8d9b4d0c4b5a4a2c67c3e63c7c78d4")
            self.assertEqual(pmtiles["sha256ChunkBytes"], 4 * 1024 * 1024)
            self.assertEqual(len(pmtiles["sha256Chunks"]), 1)

    def test_detects_corrupt_gzip(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "broken.json.gz"
            path.write_bytes(b"not a gzip file")
            with self.assertRaises((OSError, EOFError)):
                measure_gzip(path)

    def test_missing_payload_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "build-report.json").write_text(
                json.dumps({"region": "chiba"}), encoding="utf-8"
            )
            with self.assertRaises(FileNotFoundError):
                build_report(root)


if __name__ == "__main__":
    unittest.main()
