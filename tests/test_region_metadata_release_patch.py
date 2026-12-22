#!/usr/bin/env python3
import importlib.util
import unittest
from pathlib import Path

MODULE = Path(__file__).parents[1] / "tools" / "apply_region_metadata_release_patch.py"
spec = importlib.util.spec_from_file_location("region_metadata_patch", MODULE)
patcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(patcher)

SOURCE = """async function loadOfflineRegion(region) {
    graph=NaviOSMGraph.toGraph(raw);
    raw=null;
    setGraphBootPhase("poi");
    const poiBlob=await getPoi();
    setGraphBootPhase("addresses");
    const addressBlob=await getAddresses();
    setGraphBootPhase("tiles");
    const restrictions=Number(raw.metadata?.restrictionRelationsFound||0);
    const compiled=Number(raw.metadata?.turnRestrictionsCompiled||raw.turnRestrictions?.length||0);
    const unsupported=Number(raw.metadata?.turnRestrictionsUnsupported||0);
    const outside=Number(raw.metadata?.turnRestrictionsOutsideGraph||0);
}
"""

class RegionMetadataReleaseTests(unittest.TestCase):
    def test_preserves_metadata_and_turn_count_before_raw_release(self):
        patched = patcher.patch_source(SOURCE)
        self.assertLess(patched.index("const rawMeta="), patched.index("raw=null;"))
        self.assertIn("rawMeta.restrictionRelationsFound", patched)
        self.assertIn("rawMeta.turnRestrictionsCompiled||rawTurnCount", patched)
        self.assertIn("rawMeta.turnRestrictionsUnsupported", patched)
        self.assertIn("rawMeta.turnRestrictionsOutsideGraph", patched)
        self.assertNotIn("raw.metadata?.", patched[patched.index("raw=null;"):])

    def test_idempotent(self):
        once = patcher.patch_source(SOURCE)
        self.assertEqual(patcher.patch_source(once), once)

    def test_unknown_or_partial_source_fails_closed(self):
        with self.assertRaises(ValueError):
            patcher.patch_source("async function loadOfflineRegion() { raw=null; }")
        partial = SOURCE.replace("const restrictions=Number(raw.metadata?.restrictionRelationsFound||0);",
                                 "const restrictions=Number(rawMeta.restrictionRelationsFound||0);")
        with self.assertRaises(ValueError):
            patcher.patch_source(partial)

if __name__ == "__main__":
    unittest.main(verbosity=2)
