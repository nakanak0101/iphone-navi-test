#!/usr/bin/env python3
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from apply_lazy_spatial_indexes_patch import patch_graph


class LazySpatialIndexPatchTests(unittest.TestCase):
    def test_defers_both_indexes_until_first_query(self):
        source = (ROOT / "tools" / "fixtures" / "osm-graph-spatial-fixture.js").read_text(encoding="utf-8")
        patched = patch_graph(source)
        self.assertIn("spatial = null, segments = null", patched)
        self.assertIn("function buildNodeSpatialIndex(graph)", patched)
        self.assertIn("function buildSegmentIndex(graph)", patched)
        self.assertIn("graph.spatial = buildNodeSpatialIndex(graph)", patched)
        self.assertIn("graph.segments = buildSegmentIndex(graph)", patched)
        self.assertIn("graph.spatial = buildNodeSpatialIndex(graph)", patched)
        self.assertIn("graph.segments = buildSegmentIndex(graph)", patched)
        self.assertIn("if (graph.segments && Object.keys(graph.segments).length) return graph.segments;", patched)
        self.assertIn("if (graph.spatial && Object.keys(graph.spatial).length) return graph.spatial;", patched)
        graph_body = patched.split("function toGraph", 1)[1].split("function buildNodeSpatialIndex", 1)[0]
        self.assertNotIn("spatial[key] || (spatial[key] = [])).push(id)", graph_body)
        self.assertNotIn("const minLon = Math.min(a.lon, b.lon), maxLon", graph_body)
        self.assertEqual(patch_graph(patched), patched)

    def test_source_without_eager_segment_index_is_supported(self):
        source = (ROOT / "tools" / "fixtures" / "osm-graph-spatial-fixture.js").read_text(encoding="utf-8")
        start = source.index("      const a = nodes[source.from], b = nodes[source.to];")
        end = source.index("      if (consumeGraphInput) raw.edges[sourceIndex] = null;", start)
        # The adjacency push above the start marker is part of graph conversion;
        # remove only the eager segment/spatial-index block and retain adjacency.
        source = source[:start] + source[end:]
        source = source.replace("const minLon = Math.min(a.lon, b.lon), maxLon = Math.max(a.lon, b.lon);", "")
        source = source.replace("const minLat = Math.min(a.lat, b.lat), maxLat = Math.max(a.lat, b.lat);", "")
        patched = patch_graph(source)
        self.assertIn("function buildSegmentIndex(graph)", patched)
        self.assertIn("graph.segments = buildSegmentIndex(graph)", patched)
        self.assertEqual(patch_graph(patched), patched)

    def test_unknown_source_fails_closed(self):
        with self.assertRaises(ValueError):
            patch_graph("window.NaviOSMGraph = (() => {})();")


if __name__ == "__main__":
    unittest.main()
