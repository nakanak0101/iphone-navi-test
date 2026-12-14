#!/usr/bin/env python3
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from apply_v162_runtime_patches import PATCHERS


class RuntimePatchOrchestratorTests(unittest.TestCase):
    def test_validated_runtime_patches_are_applied_in_dependency_order(self):
        self.assertEqual(
            PATCHERS,
            (
                "apply_search_patch.py",
                "apply_service_worker_cache_patch.py",
                "apply_graph_memory_patch.py",
                "apply_lazy_spatial_indexes_patch.py",
                "apply_storage_preflight_patch.py",
                "apply_storage_persistence_patch.py",
                "apply_pwa_ready_status_patch.py",
                "apply_vendor_assets_pin_patch.py",
                "apply_osm_graph_compaction_patch.py",
                "apply_navigation_overlay_memory_patch.py",
            ),
        )
        self.assertEqual(len(PATCHERS), len(set(PATCHERS)), "each patcher must run once per pass")
        for patcher in PATCHERS:
            self.assertTrue((ROOT / "tools" / patcher).is_file(), patcher)

    def test_search_precedes_service_worker_cache_namespace_bump(self):
        self.assertLess(PATCHERS.index("apply_search_patch.py"),
                        PATCHERS.index("apply_service_worker_cache_patch.py"))


if __name__ == "__main__":
    unittest.main()
