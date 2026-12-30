from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from apply_maplibre_init_serialization import patch_adapter

PACKAGE=Path(sys.argv[1]) if len(sys.argv)>1 else None
if len(sys.argv)>1:sys.argv=sys.argv[:1]

class MapLibreInitSerializationPatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if PACKAGE is None:raise RuntimeError("package directory argument is required")
        cls.original=(PACKAGE/"js/maplibre-adapter.js").read_text(encoding="utf-8")

    def test_coalescing_serialization_and_failure_cleanup_contracts(self):
        patched=patch_adapter(self.original)
        for token in (
            "async function performMapInit(region, source, requestKey)",
            "let initPromise = null, initKey = null;",
            "if (initKey === requestKey) return initPromise;",
            "if (ready && map && activeInitKey === requestKey) return activeInitResult;",
            "await initPromise",
            "Only the current candidate map can publish ready state.",
            "candidateMap.remove()",
        ):
            self.assertIn(token,patched)

    def test_patch_is_idempotent(self):
        patched=patch_adapter(self.original)
        self.assertEqual(patch_adapter(patched),patched)

    def test_unknown_partial_patch_fails_closed(self):
        partial=self.original.replace(
            "async function performMapInit(region, source, requestKey)",
            "async function performMapInit_PARTIAL(region, source, requestKey)"
        )
        with self.assertRaises(ValueError):
            patch_adapter(partial)

if __name__=="__main__":unittest.main(verbosity=2)
