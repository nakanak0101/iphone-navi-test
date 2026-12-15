const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const appDir = process.argv[2];
if (!appDir) throw new Error("Usage: lazy-spatial-indexes.test.js <app-dir>");
const context = { window: {}, Math, Map, Set, Object, Number, String, Array, Error, Infinity };
vm.createContext(context);
vm.runInContext(fs.readFileSync(appDir + "/js/osm-graph.js", "utf8"), context);
const O = context.window.NaviOSMGraph;
function fixture() {
  return {
    schemaVersion: 3, region: "lazy-index-test", metadata: {},
    nodes: {
      A: { lon: 139.000, lat: 35.000 },
      B: { lon: 139.001, lat: 35.000 },
      C: { lon: 139.002, lat: 35.000 }
    },
    edges: [
      { from: "A", to: "B", km: 0.1, speed: 30, way_id: "w1" },
      { from: "B", to: "A", km: 0.1, speed: 30, way_id: "w1" },
      { from: "B", to: "C", km: 0.1, speed: 30, way_id: "w2" },
      { from: "C", to: "B", km: 0.1, speed: 30, way_id: "w2" }
    ],
    turnRestrictions: []
  };
}
const graph = O.toGraph(fixture(), { consume: true });
assert.equal(graph.spatial, null, "node spatial index is deferred after graph conversion");
assert.equal(graph.segments, null, "GPS segment index is deferred after graph conversion");
assert.deepEqual(O.nearest(graph, 139.001, 35, 0.2)?.id, "B");
assert(graph.spatial && Object.keys(graph.spatial).length > 0, "nearest() builds its node index on demand");
assert.equal(graph.segments, null, "nearest() must not build the GPS segment index");
const hits = O.nearestSegments(graph, 139.0005, 35.0001, 100, null, 8);
assert(hits.length > 0, "nearestSegments() builds its GPS segment index on demand");
assert(graph.segments && Object.keys(graph.segments).length > 0);
const segmentCount = Object.values(graph.segments).reduce((sum, list) => sum + list.length, 0);
assert(segmentCount > 0);
O.nearestSegments(graph, 139.0005, 35.0001, 100, null, 8);
assert.equal(Object.values(graph.segments).reduce((sum, list) => sum + list.length, 0), segmentCount,
  "index construction is cached and does not duplicate entries");
console.log("PASS: node and GPS segment indexes are lazy, complete, and idempotently cached");
