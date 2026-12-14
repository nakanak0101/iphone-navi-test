const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const path = process.argv[2] || "js/osm-graph.js";
const source = fs.readFileSync(path, "utf8");
const compactNode = "nodes[id] = { id, lon, lat };";
const originalNode = "nodes[id] = { id, lon, lat, x: lon, y: lat };";
const compactSegment = "const segment = { from, to: edge.to, edge };";
const originalSegment = "const segment = { from, to: edge.to, edge, minLon, maxLon, minLat, maxLat };";
assert(source.includes(compactNode),
  "OSM graph nodes should store one coordinate pair, not duplicate x/y fields");
assert(source.includes(compactSegment),
  "lazy segment index entries should not retain unused bounding boxes");

function load(sourceText) {
  const context = { window: {} };
  vm.createContext(context);
  vm.runInContext(sourceText, context, { filename: path });
  return context.window.NaviOSMGraph;
}

// Reconstruct the pre-compaction representation as a same-source reference.
// Only the two removed object properties differ; all calculations are identical.
const referenceSource = source
  .replace(compactNode, originalNode)
  .replace(compactSegment, originalSegment);
assert.notEqual(referenceSource, source, "reference source must restore both removed fields");

const fixture = {
  schemaVersion: 3,
  region: "compaction-fixture",
  metadata: { source: "fixture" },
  nodes: {
    A: { lon: 139.0, lat: 35.0 },
    B: { lon: 139.001, lat: 35.0 },
    C: { lon: 139.002, lat: 35.0 },
    D: { lon: 139.001, lat: 35.001 }
  },
  edges: [
    { from: "A", to: "B", km: 0.1, speed: 40, way_id: "way-1", highway: "residential", name: "A-B" },
    { from: "B", to: "C", km: 0.1, speed: 30, way_id: "way-2", highway: "primary", name: "B-C" },
    { from: "B", to: "D", km: 0.2, speed: 25, way_id: "way-3", highway: "secondary", name: "B-D" }
  ],
  turnRestrictions: [
    { viaNode: "B", fromWay: "way-1", toWay: "way-2", kind: "no", restriction: "no_straight_on" }
  ]
};
const clone = () => JSON.parse(JSON.stringify(fixture));
const reference = load(referenceSource);
const compact = load(source);
const plain = value => JSON.parse(JSON.stringify(value));
const referenceGraph = reference.toGraph(clone(), { consume: true });
const compactRaw = clone();
const compactGraph = compact.toGraph(compactRaw, { consume: true });

assert.equal(compactRaw.nodes, null, "consume mode must still release source nodes");
assert.equal(compactRaw.edges, null, "consume mode must still release source edges");
assert.equal(compactGraph.nodes.A.x, undefined);
assert.equal(compactGraph.nodes.A.y, undefined);
assert.equal(referenceGraph.nodes.A.x, 139.0);
assert.equal(referenceGraph.nodes.A.y, 35.0);
assert.deepEqual(
  Object.keys(compactGraph.nodes).sort().map(id => [
    id, compactGraph.nodes[id].lon, compactGraph.nodes[id].lat
  ]),
  Object.keys(referenceGraph.nodes).sort().map(id => [
    id, referenceGraph.nodes[id].lon, referenceGraph.nodes[id].lat
  ])
);
assert.deepEqual(
  plain(Object.keys(compactGraph.adjacency).sort().map(id => compactGraph.adjacency[id].map(e => [
    e.from, e.to, e.km, e.speed, e.way_id, e.edgeIndex
  ]))),
  plain(Object.keys(referenceGraph.adjacency).sort().map(id => referenceGraph.adjacency[id].map(e => [
    e.from, e.to, e.km, e.speed, e.way_id, e.edgeIndex
  ])))
);
assert.deepEqual(plain(compactGraph.turnRestrictions), plain(referenceGraph.turnRestrictions));

const queries = [
  [139.0005, 35.00001, 100, null],
  [139.001, 35.0008, 120, 90],
  [139.0018, 35.00002, 80, 270],
  [139.0001, 35.0001, 150, 180]
];
for (const [lon, lat, radius, heading] of queries) {
  assert.deepEqual(
    JSON.parse(JSON.stringify(compact.nearestSegments(compactGraph, lon, lat, radius, heading, 8))),
    JSON.parse(JSON.stringify(reference.nearestSegments(referenceGraph, lon, lat, radius, heading, 8))),
    "GPS snap results must remain identical to the pre-compaction representation"
  );
  assert.deepEqual(
    plain(compact.nearest(compactGraph, lon, lat, 1)),
    plain(reference.nearest(referenceGraph, lon, lat, 1)),
    "nearest-node results must remain identical"
  );
}

const indexedSegments = Object.values(compactGraph.segments).flat();
assert(indexedSegments.length > 0);
for (const segment of indexedSegments) {
  assert.deepEqual(Object.keys(segment).sort(), ["edge", "from", "to"]);
  assert.equal(typeof segment.edge.km, "number");
}
console.log("PASS: compact OSM node/segment fields; 4 GPS snap and nearest-node parity queries match reference");
