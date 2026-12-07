import importlib.util
from pathlib import Path
import unittest

PATH = Path(__file__).resolve().parents[1] / "tools" / "estimate_csr_bytes.py"
SPEC = importlib.util.spec_from_file_location("estimate_csr_bytes", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class CsrMemoryEstimateTests(unittest.TestCase):
    def test_chiba_array_footprint(self):
        result = MODULE.estimate_bytes(1_941_701, 4_166_791, 353, 575)
        self.assertEqual(result["coordinates"], 15_533_608)
        self.assertEqual(result["offsets"], 7_766_808)
        self.assertEqual(result["targets"], 16_667_164)
        self.assertEqual(result["edge_way"], 16_667_164)
        self.assertEqual(result["speed"], 16_667_164)
        self.assertEqual(result["fixed_array_total"], 98_311_232)
        self.assertEqual(result["restricted_node_ids"], 1_412)
        self.assertEqual(result["restricted_node_offsets"], 1_416)
        self.assertEqual(result["restriction_from_way"], 2_300)
        self.assertEqual(result["restriction_kind"], 575)
        self.assertEqual(result["dijkstra_gscore"], (4_166_791 + 1) * 8)
        self.assertEqual(result["dijkstra_parent"], (4_166_791 + 1) * 4)
        self.assertEqual(result["dijkstra_workspace_without_heap"], 50_001_504)

    def test_peak_scenario_includes_heap_and_temporary_copy(self):
        result = MODULE.estimate_bytes(
            1_941_701, 4_166_791, 353, 575,
            heap_entry_capacity=4_166_792,
            input_copy_bytes=98_311_232,
            extra_resident_bytes=200_000_000,
        )
        self.assertEqual(result["search_workspace_estimate"],
                         50_001_504 + 50_001_504)
        self.assertEqual(result["peak_scenario_estimate"],
                         98_311_232 + 50_001_504 + (4_166_792 * 12)
                         + 98_311_232 + 200_000_000)

    def test_zero_graph(self):
        result = MODULE.estimate_bytes(0, 0, 0, 0)
        self.assertEqual(result["fixed_array_total"], 8)


if __name__ == "__main__":
    unittest.main()
