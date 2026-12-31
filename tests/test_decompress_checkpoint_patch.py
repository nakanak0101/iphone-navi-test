from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from apply_decompress_checkpoint_patch import patch_app

PACKAGE=Path(sys.argv[1]) if len(sys.argv)>1 else None
if len(sys.argv)>1:sys.argv=sys.argv[:1]

class DecompressCheckpointAppPatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if PACKAGE is None:raise RuntimeError("package directory argument is required")
        cls.original=(PACKAGE/"js/app.js").read_text(encoding="utf-8")

    def test_checkpoint_summary_is_enum_numeric_and_build_scoped(self):
        patched=patch_app(self.original)
        for token in (
            'function formatDecompressCheckpointSummary(marker)',
            '["E1", "E2", "E3", "E4", "E5", "E6"]',
            "Number.isSafeInteger(record.expandedBytes)",
            "record.buildId",
            'record.mode === "E6"',
            "record.elapsedThroughHeartbeatMs",
            "record.nodeCount",
            "record.edgeCount",
            "const checkpointSummary = formatDecompressCheckpointSummary(priorGraphBootAttempt);",
        ):
            self.assertIn(token,patched)
        self.assertNotIn("record.coordinates",patched)
        self.assertNotIn("record.address",patched)

    def test_patch_is_idempotent(self):
        patched=patch_app(self.original)
        self.assertEqual(patch_app(patched),patched)

    def test_partial_checkpoint_patch_fails_closed(self):
        patched=patch_app(self.original)
        partial=patched.replace(
            "const checkpointSummary = formatDecompressCheckpointSummary(priorGraphBootAttempt);",
            "const checkpointSummary = '';"
        )
        with self.assertRaises(ValueError):
            patch_app(partial)

if __name__=="__main__":unittest.main(verbosity=2)
