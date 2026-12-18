import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from finalize_package_integrity import CHUNK_BYTES, finalize


class PackageIntegrityTests(unittest.TestCase):
    def test_pmtiles_full_and_chunk_hashes_are_written_to_report_and_catalog(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            region = root / "chiba"
            region.mkdir()
            payload = bytes((i % 251 for i in range(CHUNK_BYTES + 123)))
            (region / "chiba.pmtiles").write_bytes(payload)
            report = {"region": "chiba", "files": [{"key": "chiba", "name": "chiba.pmtiles"}]}
            (region / "build-report.json").write_text(json.dumps(report), encoding="utf-8")
            catalog = {"regions": {"chiba": {"files": [{"key": "chiba", "name": "chiba.pmtiles"}]}}}
            catalog_path = root / "catalog.json"
            catalog_path.write_text(json.dumps(catalog), encoding="utf-8")
            result = finalize(region, catalog_path, "abc", "123", "1")
            expected = hashlib.sha256(payload).hexdigest()
            updated = json.loads(catalog_path.read_text())
            entry = updated["regions"]["chiba"]["files"][0]
            self.assertEqual(entry["sha256"], expected)
            self.assertEqual(entry["sha256ChunkBytes"], CHUNK_BYTES)
            self.assertEqual(entry["sha256Chunks"], [
                hashlib.sha256(payload[:CHUNK_BYTES]).hexdigest(),
                hashlib.sha256(payload[CHUNK_BYTES:]).hexdigest()
            ])
            self.assertEqual(result["bytes"], len(payload))
            self.assertEqual(result["sha256"], expected)


if __name__ == "__main__":
    unittest.main()
