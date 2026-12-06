from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from apply_graph_memory_patch import patch_app, patch_osm_graph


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
      const cells = [];
      if ((x1 - x0 + 1) * (y1 - y0 + 1) <= 64) {
        for (let x = x0; x <= x1; x++) for (let y = y0; y <= y1; y++) cells.push(x + ":" + y);
      } else {
        cells.push("0:0", "0:0");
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
        self.assertIn("const cellsAreUnique = (x1 - x0 + 1) * (y1 - y0 + 1) <= 64;", patched)
        short_branch = patched.split("if (cellsAreUnique) {", 1)[1].split("} else {", 1)[0]
        long_branch = patched.split("} else {", 1)[1].split("}", 1)[0]
        self.assertNotIn("new Set(cells)", short_branch)
        self.assertIn("new Set(cells)", long_branch)
        self.assertEqual(patch_osm_graph(patched), patched)

    def test_app_uses_consume_mode_and_reads_graph_metadata_afterward(self):
        patched = patch_app(APP_FIXTURE)
        self.assertIn("let raw=JSON.parse", patched)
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
