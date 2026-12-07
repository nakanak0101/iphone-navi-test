import importlib.util
from pathlib import Path
import unittest

PATH = Path(__file__).resolve().parents[1] / "tools" / "estimate_csr_bytes.py"
SPEC = importlib.util.spec_from_file_location("estimate_csr_bytes", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class CsrMemoryEstimateTests(unittest.TestCase):
    def test_chiba_array_footprint(self):
        result = MODULE.estimate_bytes(1_941_701, 4_166_791, 587, 587)
        self.assertEqual(result["coordinates"], 15_533_608)
        self.assertEqual(result["offsets"], 7_766_808)
        self.assertEqual(result["targets"], 16_667_164)
        self.assertEqual(result["edge_way"], 16_667_164)
        self.assertEqual(result["speed"], 16_667_164)
        self.assertEqual(result["total"], 98_313_224)
        self.assertEqual(result["restricted_node_offsets"], 2_352)

    def test_zero_graph(self):
        result = MODULE.estimate_bytes(0, 0, 0, 0)
        self.assertEqual(result["total"], 8)


if __name__ == "__main__":
    unittest.main()
