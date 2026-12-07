import importlib.util
from pathlib import Path
import unittest

PATH = Path(__file__).resolve().parents[1] / "tools" / "estimate_csr_bytes.py"
SPEC = importlib.util.spec_from_file_location("estimate_csr_bytes", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class CsrMemoryEstimateTests(unittest.TestCase):
    def test_chiba_graph_and_workspace_are_separate(self):
        result = MODULE.estimate_bytes(1_941_701, 4_166_791, 353, 575)
        arrays = result["graph_arrays"]
        workspace = result["route_workspace"]
        self.assertEqual(arrays["coordinates"], 15_533_608)
        self.assertEqual(arrays["offsets"], 7_766_808)
        self.assertEqual(arrays["targets"], 16_667_164)
        self.assertEqual(arrays["edge_way"], 16_667_164)
        self.assertEqual(arrays["fixed_array_total"], 98_311_232)
        self.assertEqual(arrays["restricted_node_ids"], 1_412)
        self.assertEqual(arrays["restricted_node_offsets"], 1_416)
        self.assertEqual(arrays["restriction_from_way"], 2_300)
        self.assertEqual(arrays["restriction_kind"], 575)
        self.assertEqual(workspace["dijkstra_gscore"], (4_166_791 + 1) * 8)
        self.assertEqual(workspace["dijkstra_parent"], (4_166_791 + 1) * 4)
        self.assertEqual(workspace["workspace_without_heap"], 50_001_504)
        self.assertIsNone(workspace["heap_entry_bytes_estimate"])

    def test_heap_and_input_copy_are_explicit_scenarios(self):
        result = MODULE.estimate_bytes(
            1_941_701, 4_166_791, 353, 575,
            heap_entry_capacity=4_166_792,
            input_copy_bytes=98_311_232,
            other_resident_bytes=200_000_000,
        )
        arrays = result["graph_arrays"]
        workspace = result["route_workspace"]
        scenario = result["scenario"]
        self.assertEqual(workspace["workspace_with_heap_estimate"],
                         50_001_504 + 4_166_792 * 12)
        self.assertEqual(scenario["peak_scenario_without_heap"],
                         98_311_232 + 50_001_504 + 98_311_232 + 200_000_000)
        self.assertEqual(scenario["peak_scenario_with_heap_estimate"],
                         scenario["peak_scenario_without_heap"] + 4_166_792 * 12)

    def test_zero_graph(self):
        result = MODULE.estimate_bytes(0, 0, 0, 0)
        self.assertEqual(result["graph_arrays"]["fixed_array_total"], 8)

    def test_rejects_invalid_counts_and_scenarios(self):
        with self.assertRaises(ValueError):
            MODULE.estimate_bytes(-1, 0, 0, 0)
        with self.assertRaises(ValueError):
            MODULE.estimate_bytes(2, 1, 2, 1, heap_entry_capacity=-1)
        with self.assertRaises(ValueError):
            MODULE.estimate_bytes(2, 1, 1, 1, input_copy_bytes=-5)


if __name__ == "__main__":
    unittest.main()
