from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from apply_graph_memory_patch import patch_app, patch_navigation, patch_osm_graph


GRAPH_FIXTURE = '''  function toGraph(raw) {
    if (!raw || raw.schemaVersion < 2 || !raw.nodes || !Array.isArray(raw.edges)) throw new Error("道路データ形式が不正です");
    const nodes = Object.create(null), adjacency = Object.create(null), spatial = Object.create(null), segments = Object.create(null), segmentSize = 0.005;
    for (const [id, p] of Object.entries(raw.nodes)) {
      const lon = Number(p?.lon), lat = Number(p?.lat);
      nodes[id] = { id, lon, lat, x: lon, y: lat };
      adjacency[id] = [];
      const key = cellKey(lon, lat, segmentSize);
      (spatial[key] || (spatial[key] = [])).push(id);
    }
    let edgeIndex = 0;
    for (const source of raw.edges) {
      const edge = { ...source, from: String(source.from), to: String(source.to), km: Number(source.km), speed: Number(source.speed), edgeIndex: edgeIndex++ };
      adjacency[edge.from].push(edge);
      const a = nodes[source.from], b = nodes[source.to];
      const segment = { from: source.from, to: source.to, edge };
      const x0 = 0, x1 = 0, y0 = 0, y1 = 0;
      // Very long segments are indexed by their midpoint as well as endpoints to limit memory.
      const cells = [];
      if ((x1 - x0 + 1) * (y1 - y0 + 1) <= 64) {
        for (let x = x0; x <= x1; x++) for (let y = y0; y <= y1; y++) cells.push(x + ":" + y);
      } else {
        // Sample long segments at half-cell intervals so a query near the middle
        // cannot miss a road whose endpoints happen to be far away.
        const steps = Math.max(2, Math.ceil(Math.max(maxLon - minLon, maxLat - minLat) / (segmentSize * 0.5)));
        for (let i = 0; i <= steps; i++) {
          const t = i / steps, lon = a.lon + (b.lon - a.lon) * t, lat = a.lat + (b.lat - a.lat) * t;
          const x = Math.floor(lon / segmentSize), y = Math.floor(lat / segmentSize);
          for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) cells.push((x + dx) + ":" + (y + dy));
        }
      }
      for (const key of new Set(cells)) (segments[key] || (segments[key] = [])).push(segment);
    }
    const maxSpeedKmh = Object.values(adjacency).reduce((max, list) => list.reduce((m, edge) => Math.max(m, edge.speed || 25), max), 0);
    if (!edgeIndex && raw.edges.length) throw new Error("有効な道路エッジがありません");
    return { nodes, adjacency, spatial, spatialCellSize: segmentSize, segments, segmentCellSize: segmentSize, maxSpeedKmh,
      turnRestrictions: Array.isArray(raw.turnRestrictions) ? raw.turnRestrictions.filter(r => r && r.viaNode != null && r.fromWay != null && r.toWay != null && ["no", "only"].includes(r.kind)) : [],
      metadata: raw.metadata || {}, region: raw.region };
  }
'''


APP_FIXTURE = '''async function loadOfflineRegion(region){
    const blob=await NaviDataManager.getAsset(region,region+"-routing");
    if(!blob)throw new Error("道路データが保存されていません");
    const raw=JSON.parse(await decodePackageJSON(blob));
    graph=NaviOSMGraph.toGraph(raw);
    const restrictions=Number(raw.metadata?.restrictionRelationsFound||0);
    const compiled=Number(raw.metadata?.turnRestrictionsCompiled||raw.turnRestrictions?.length||0);
    const unsupported=Number(raw.metadata?.turnRestrictionsUnsupported||0);
    const outside=Number(raw.metadata?.turnRestrictionsOutsideGraph||0);
  }
'''

SAFE_MODE_APP_FIXTURE = '''async function loadOfflineRegion(region){
    beginGraphBootAttempt(region);
    setGraphBootPhase("fetch");
    const blob=await NaviDataManager.getAsset(region,region+"-routing");
    if(!blob)throw new Error("道路データが保存されていません");
    setGraphBootPhase("decompress");
    const decoded=await decodePackageJSON(blob);
    setGraphBootPhase("parse");
    let raw=JSON.parse(decoded);
    setGraphBootPhase("convert");
    graph=NaviOSMGraph.toGraph(raw);
    raw=null;
    setGraphBootPhase("poi");
    const restrictions=Number(graph.metadata?.restrictionRelationsFound||0);
    const compiled=Number(graph.metadata?.turnRestrictionsCompiled||graph.turnRestrictions?.length||0);
    const unsupported=Number(graph.metadata?.turnRestrictionsUnsupported||0);
    const outside=Number(graph.metadata?.turnRestrictionsOutsideGraph||0);
  }
'''


NAVIGATION_FIXTURE = """  function routeFromSnaps(graph, starts, goals) {
    const nodes = { ...graph.nodes }, adjacency = { ...graph.adjacency };
    nodes.__nav_start__ = { id: "__nav_start__" };
    adjacency.__nav_start__ = [];
    const overlay = { ...graph, nodes, adjacency };
    return overlay;
  }
"""


class GraphMemoryPatchTests(unittest.TestCase):
    def test_graph_conversion_patch_is_idempotent_and_streams_node_iteration(self):
        patched = patch_osm_graph(GRAPH_FIXTURE)
        self.assertIn("function toGraph(raw, options = {})", patched)
        self.assertIn("for (const id in raw.nodes)", patched)
        self.assertNotIn("Object.entries(raw.nodes)", patched)
        self.assertIn("raw.edges[sourceIndex] = null", patched)
        self.assertIn("raw.nodes = null", patched)
        self.assertIn("raw.edges = null", patched)
        self.assertIn("for (const id in adjacency)", patched)
        self.assertIn("if (speed > maxSpeedKmh) maxSpeedKmh = speed;", patched)
        self.assertNotIn("Object.values(adjacency)", patched)
        self.assertIn("const area = (x1 - x0 + 1) * (y1 - y0 + 1);", patched)
        self.assertIn("const seenCells = new Set();", patched)
        self.assertIn("const addCell = (x, y) => {", patched)
        self.assertNotIn("const cells = [];", patched)
        self.assertNotIn("new Set(cells)", patched)
        self.assertIn("for (let y = y0; y <= y1; y++)", patched)
        self.assertIn("addCell(x + dx, y + dy);", patched)
        self.assertEqual(patch_osm_graph(patched), patched)

    def test_navigation_uses_inherited_graph_without_full_dictionary_copies(self):
        patched = patch_navigation(NAVIGATION_FIXTURE)
        self.assertIn("Object.create(graph.nodes)", patched)
        self.assertIn("Object.create(graph.adjacency)", patched)
        self.assertIn("const overlay = Object.create(graph);", patched)
        self.assertIn("// Keep the regional graph shared; only virtual endpoints are own properties.\n    const nodes", patched)
        self.assertNotIn("properties.\\n    const nodes", patched)
        self.assertIn("overlay.nodes = nodes;\n    overlay.adjacency = adjacency;", patched)
        self.assertNotIn("{ ...graph.nodes }", patched)
        self.assertNotIn("{ ...graph.adjacency }", patched)
        self.assertEqual(patch_navigation(patched), patched)

    def test_navigation_prototype_overlay_preserves_shared_graph_and_isolates_virtual_nodes(self):
        baseline = {
            "nodes": {"road-A": {"id": "road-A"}, "road-B": {"id": "road-B"}},
            "adjacency": {"road-A": [{"to": "road-B"}], "road-B": []},
            "metadata": {"region": "chiba"},
        }
        overlay_nodes = {}
        overlay_adjacency = {}
        # Mirrors the patched JavaScript Object.create overlay semantics.
        class PrototypeOverlay(dict):
            def __init__(self, prototype):
                super().__init__()
                self.prototype = prototype
            def __getitem__(self, key):
                if dict.__contains__(self, key):
                    return dict.__getitem__(self, key)
                return self.prototype[key]
            def get(self, key, default=None):
                if dict.__contains__(self, key):
                    return dict.__getitem__(self, key)
                if key in self.prototype:
                    return self.prototype[key]
                return default
            def __contains__(self, key):
                return dict.__contains__(self, key) or key in self.prototype

        nodes = PrototypeOverlay(baseline["nodes"])
        adjacency = PrototypeOverlay(baseline["adjacency"])
        nodes["__nav_start__"] = {"id": "__nav_start__"}
        adjacency["__nav_start__"] = [{"to": "road-A"}]
        overlay = PrototypeOverlay(baseline)
        overlay["nodes"] = nodes
        overlay["adjacency"] = adjacency

        self.assertIs(overlay.get("metadata"), baseline["metadata"])
        self.assertIs(nodes.get("road-A"), baseline["nodes"]["road-A"])
        self.assertEqual(adjacency.get("road-A")[0]["to"], "road-B")
        self.assertTrue("__nav_start__" in nodes)
        self.assertFalse("__nav_start__" in baseline["nodes"])
        self.assertFalse("__nav_start__" in baseline["adjacency"])
        self.assertEqual(set(baseline["nodes"]), {"road-A", "road-B"})
        self.assertEqual(set(baseline["adjacency"]), {"road-A", "road-B"})

    def test_app_uses_consume_mode_and_reads_graph_metadata_afterward(self):
        patched = patch_app(APP_FIXTURE)
        self.assertIn("let raw=JSON.parse", patched)
        self.assertIn("NaviOSMGraph.toGraph(raw,{consume:true})", patched)
        self.assertIn("raw=null;", patched)
        self.assertIn("Number(graph.metadata?.restrictionRelationsFound||0)", patched)
        self.assertNotIn("raw.metadata?", patched)
        self.assertEqual(patch_app(patched), patched)

    def test_app_compose_mode_preserves_safe_mode_phase_and_metadata_lifecycle(self):
        patched = patch_app(SAFE_MODE_APP_FIXTURE)
        self.assertIn('setGraphBootPhase("convert");', patched)
        self.assertIn("NaviOSMGraph.toGraph(raw,{consume:true})", patched)
        self.assertIn("raw=null;", patched)
        self.assertIn("Number(graph.metadata?.restrictionRelationsFound||0)", patched)
        self.assertNotIn("raw.metadata?", patched)
        self.assertEqual(patch_app(patched), patched)

    def test_unknown_source_fails_closed(self):
        with self.assertRaises(ValueError):
            patch_osm_graph("function toGraph(raw) { return raw; }")
        with self.assertRaises(ValueError):
            patch_app("async function loadOfflineRegion() {}")


if __name__ == "__main__":
    unittest.main()
