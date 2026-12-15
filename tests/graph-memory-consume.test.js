const fs = require("fs");
const vm = require("vm");
const assert = require("assert/strict");

const appDir = process.argv[2];
if (!appDir) throw new Error("Usage: node graph-memory-consume.test.js <app-dir>");

const context = { window: {}, Math, Map, Set, Object, Number, String, Array, Error };
vm.createContext(context);
for (const file of ["js/osm-graph.js", "js/router.js"]) {
  const source = fs.readFileSync(appDir + "/" + file, "utf8");
  vm.runInContext(source, context, { filename: file });
}
const O = context.window.NaviOSMGraph;
const R = context.window.NaviRouter;
assert(O && R, "graph and router modules loaded");

function fixture() {
  return {
    schemaVersion: 3,
    region: "memory-test",
    metadata: { restrictionRelationsFound: 1, turnRestrictionsCompiled: 1 },
    nodes: {
      A: { lon: 139.0, lat: 35.0 },
      B: { lon: 139.001, lat: 35.0 },
      C: { lon: 139.002, lat: 35.0 }
    },
    edges: [
      { from: "A", to: "B", km: 0.1, speed: 30, way_id: "w1" },
      { from: "B", to: "C", km: 0.1, speed: 30, way_id: "w2" }
    ],
    turnRestrictions: [
      { viaNode: "B", fromWay: "w1", toWay: "w2", kind: "no" }
    ]
  };
}

// Default API remains non-destructive for existing callers.
const preserved = fixture();
const preservedNodes = preserved.nodes;
const preservedEdges = preserved.edges;
const graphDefault = O.toGraph(preserved);
assert.equal(preserved.nodes, preservedNodes);
assert.equal(preserved.edges, preservedEdges);
assert.equal(graphDefault.region, "memory-test");
assert.equal(graphDefault.turnRestrictions.length, 1);

// App startup opts in: raw source node values and edge objects are released as conversion proceeds.
const consumed = fixture();
const releasedNodeIds = [];
const sourceNodes = consumed.nodes;
consumed.nodes = new Proxy(sourceNodes, {
  set(target, key, value) {
    if (value === null && Object.prototype.hasOwnProperty.call(target, key)) {
      releasedNodeIds.push(String(key));
    }
    return Reflect.set(target, key, value);
  }
});
const graphConsumed = O.toGraph(consumed, { consume: true });
assert.deepEqual(releasedNodeIds.sort(), ["A", "B", "C"],
  "each parsed node object must be released during its own conversion, not only after the full node loop");
assert.equal(consumed.nodes, null, "consumed raw node dictionary is released");
assert.equal(consumed.edges, null, "consumed raw edge array is released");
assert.equal(graphConsumed.spatial, null, "node spatial index is deferred until nearest() is used");
assert.equal(graphConsumed.segments, null, "GPS segment index is deferred until nearestSegments() is used");
assert(graphConsumed.nodes.A && graphConsumed.nodes.C, "converted node dictionary remains available");
assert.equal(graphConsumed.adjacency.A[0].to, "B");
assert.equal(graphConsumed.metadata.restrictionRelationsFound, 1);
assert.equal(graphConsumed.turnRestrictions.length, 1);
const shortHits = O.nearestSegments(graphConsumed, 139.001, 35.0001, 50, null, 4);
assert(shortHits.some(hit => hit.edge.way_id === "w1" || hit.edge.way_id === "w2"),
  "short road segments remain available to GPS map matching after consuming conversion");
assert(graphConsumed.segments && Object.keys(graphConsumed.segments).length > 0,
  "nearestSegments builds the GPS segment index on demand");
assert.equal(graphConsumed.spatial, null, "GPS matching does not build the separate node spatial index");
assert.equal(O.nearest(graphConsumed, 139.001, 35.0001, 0.2)?.id, "B");
assert(graphConsumed.spatial && Object.keys(graphConsumed.spatial).length > 0,
  "nearest() builds the node spatial index on demand");
const blockedRoute = R.findPath(graphConsumed, "A", "C", "shortest");
assert.equal(blockedRoute, null, "compiled no-turn restriction remains active after consuming conversion");

const routableRaw = fixture();
routableRaw.turnRestrictions = [];
const routableGraph = O.toGraph(routableRaw, { consume: true });
const route = R.findPath(routableGraph, "A", "C", "shortest");
assert(route && route.path.join(",") === "A,B,C", "converted graph remains routable");

const longRaw = {
  schemaVersion: 3,
  region: "long-segment-test",
  nodes: {
    L0: { lon: 139.0, lat: 35.0 },
    L1: { lon: 139.5, lat: 35.0 }
  },
  edges: [
    { from: "L0", to: "L1", km: 45.5, speed: 60, way_id: "long-way" }
  ],
  turnRestrictions: [],
  metadata: {}
};
const longGraph = O.toGraph(longRaw, { consume: true });
assert.equal(longGraph.segments, null, "long-segment index is also lazy");
const longHits = O.nearestSegments(longGraph, 139.25, 35.0001, 50, null, 4);
assert(longHits.some(hit => hit.edge.way_id === "long-way"),
  "long sampled segment remains discoverable by GPS map matching");
for (const list of Object.values(longGraph.segments)) {
  assert.equal(new Set(list).size, list.length,
    "long-road cell sampling deduplicates repeated spatial-cell references");
}
assert(longGraph.segments && Object.keys(longGraph.segments).length > 64,
  "long segment remains indexed across sampled cells");
console.log("PASS: input consumption preserves routing; short segments avoid Set; long segments remain deduplicated");

