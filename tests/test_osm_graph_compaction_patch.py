#!/usr/bin/env python3
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from apply_osm_graph_compaction_patch import (
    NODE_OLD, NODE_NEW, SEGMENT_FOR_EAGER_OLD, SEGMENT_FOR_EAGER_NEW,
    SEGMENT_FOR_LAZY_OLD, SEGMENT_FOR_LAZY_NEW, patch_text,
)

class OSMGraphCompactionPatchTests(unittest.TestCase):
    def test_eager_index_source_is_compacted_and_idempotent(self):
        source = "\n".join((NODE_OLD, SEGMENT_FOR_EAGER_OLD))
        patched = patch_text(source)
        self.assertEqual(patched, "\n".join((NODE_NEW, SEGMENT_FOR_EAGER_NEW)))
        self.assertEqual(patch_text(patched), patched)

    def test_lazy_index_source_is_compacted_and_idempotent(self):
        source = "\n".join((NODE_OLD, SEGMENT_FOR_LAZY_OLD))
        patched = patch_text(source)
        self.assertEqual(patched, "\n".join((NODE_NEW, SEGMENT_FOR_LAZY_NEW)))
        self.assertEqual(patch_text(patched), patched)

    def test_lazy_segment_already_compact_is_supported(self):
        source = "\n".join((NODE_OLD, SEGMENT_FOR_LAZY_NEW))
        patched = patch_text(source)
        self.assertEqual(patched, "\n".join((NODE_NEW, SEGMENT_FOR_LAZY_NEW)))
        self.assertEqual(patch_text(patched), patched)

    def test_partial_patch_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "partially applied"):
            patch_text("\n".join((NODE_NEW, SEGMENT_FOR_LAZY_OLD)))

    def test_unknown_source_fails_closed(self):
        with self.assertRaises(ValueError):
            patch_text("nodes[id] = { id, lon, lat, x: lon };")

if __name__ == "__main__":
    unittest.main()
