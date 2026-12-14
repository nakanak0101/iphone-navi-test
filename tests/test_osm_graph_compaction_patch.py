#!/usr/bin/env python3
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from apply_osm_graph_compaction_patch import (
    NODE_OLD, NODE_NEW, SEGMENT_OLD, SEGMENT_NEW, patch_text,
)

class OSMGraphCompactionPatchTests(unittest.TestCase):
    def test_removes_only_unused_fields_and_is_idempotent(self):
        source = "\n".join((NODE_OLD, SEGMENT_OLD))
        patched = patch_text(source)
        self.assertEqual(patched, "\n".join((NODE_NEW, SEGMENT_NEW)))
        self.assertEqual(patch_text(patched), patched)

    def test_preexisting_compact_segment_is_supported_and_idempotent(self):
        source = "\n".join((NODE_OLD, SEGMENT_NEW))
        patched = patch_text(source)
        self.assertEqual(patched, "\n".join((NODE_NEW, SEGMENT_NEW)))
        self.assertEqual(patch_text(patched), patched)

    def test_preexisting_compact_nodes_with_old_segment_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "partially applied"):
            patch_text("\n".join((NODE_NEW, SEGMENT_OLD)))

    def test_partial_patch_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "partially applied"):
            patch_text("\n".join((NODE_NEW, SEGMENT_OLD)))

    def test_unknown_source_fails_closed(self):
        with self.assertRaises(ValueError):
            patch_text("nodes[id] = { id, lon, lat, x: lon };")

if __name__ == "__main__":
    unittest.main()
