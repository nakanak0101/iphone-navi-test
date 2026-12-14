const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const path = process.argv[2] || "js/osm-graph.js";
const source = fs.readFileSync(path, "utf8");
assert(source.includes("nodes[id] = { id, lon, lat };"),
  "OSM graph nodes should store one coordinate pair, not duplicate x/y fields");
assert(source.includes("const segment = { from: source.from, to: source.to, edge };"),
  "segment index entries should not retain unused bounding boxes");

const context = { window: {} };
vm.createContext(context);
vm.runInContext(source, context, { filename: path });
const OSM = context.window.NaviOSMGraph;

const raw = {
  schemaVersion: 3,
  region: "compaction-fixture",
  metadata: { source: "fixture" },
  nodes: {
    A: { lon: 139.0, lat: 35.0 },
    B: { lon: 139.001, lat: 35.0 },
    C: { lon: 139.002, lat: 35.0 }
  },
  edges: [
    { from: "A", to: "B", km: 0.1, speed: 40, way_id: "way-1", highway: "residential", name: "A-B" },
    { from: "B", to: "C", km: 0.1, speed: 30, way_id: "way-2", highway: "primary", name: "B-C" }
  ],
  turnRestrictions: []
};

const graph = OSM.toGraph(raw, { consume: true });
assert.equal(raw.nodes, null, "consume mode must still release source nodes");
assert.equal(raw.edges, null, "consume mode must still release source edges");
assert.deepEqual(
  [graph.nodes.A.lon, graph.nodes.A.lat, graph.nodes.B.lon, graph.nodes.B.lat],
  [139.0, 35.0, 139.001, 35.0]
);
assert(!Object.hasOwn(graph.nodes.A, "x"));
assert(!Object.hasOwn(graph.nodes.A, "y"));

const hits = OSM.nearestSegments(graph, 139.0005, 35.00001, 100, null, 8);
assert(hits.length > 0, "GPS snap candidates must remain available");
const indexedSegments = Object.values(graph.segments).flat();
assert(indexedSegments.length > 0);
for (const segment of indexedSegments) {
  assert.deepEqual(Object.keys(segment).sort(), ["edge", "from", "to"]);
  assert.equal(typeof segment.edge.km, "number");
}
assert.equal(hits[0].from, "A");
assert.equal(hits[0].to, "B");
assert(Number.isFinite(hits[0].distanceM));
assert(Number.isFinite(hits[0].t));
console.log("PASS: compact OSM node/segment fields; consume semantics and GPS snap behavior preserved");
