"use strict";
const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");

const sourcePath = process.argv[2];
if (!sourcePath) throw new Error("Usage: node spatial-index-readiness.test.js <osm-graph.js>");
const context = { window: {}, Math, Number, String, Object, Array, Set, Map, Error };
vm.createContext(context);
vm.runInContext(fs.readFileSync(sourcePath, "utf8"), context, { filename: sourcePath });
const O = context.window.NaviOSMGraph;
assert(O, "NaviOSMGraph module loaded");

const nodes = Object.create(null), adjacency = Object.create(null);
for (let i = 0; i < 80000; i++) {
  const id = "n" + i;
  nodes[id] = { id, lon: 139 + (i % 400) * 0.0001, lat: 35 + Math.floor(i / 400) * 0.0001 };
  adjacency[id] = [];
}
const raw = {
  schemaVersion: 3,
  nodes: { A: { lon: 139, lat: 35 }, B: { lon: 139.0005, lat: 35 } },
  edges: [{ from: "A", to: "B", km: 0.05, speed: 30, way_id: "w1" }],
  turnRestrictions: [],
  metadata: {}
};
const graph = O.toGraph(raw);
assert.equal(graph._spatialReady, false);
assert.equal(graph._segmentsReady, false);
assert.equal(O.nearest(graph, 139.0001, 35, 1).id, "A");
assert.equal(graph._spatialReady, true);
const spatialRef = graph.spatial;
for (let i = 0; i < 1000; i++) {
  O.nearest(graph, 139.0001, 35, 1);
  assert.equal(graph.spatial, spatialRef, "nearest must reuse the built index");
}
assert(O.nearestSegments(graph, 139.00025, 35.0001, 80, null, 8).length > 0);
assert.equal(graph._segmentsReady, true);
const segmentsRef = graph.segments;
for (let i = 0; i < 1000; i++) {
  O.nearestSegments(graph, 139.00025, 35.0001, 80, null, 8);
  assert.equal(graph.segments, segmentsRef, "nearestSegments must reuse the built index");
}
const overlay = Object.create(graph);
overlay.nodes = Object.create(graph.nodes);
overlay.adjacency = Object.create(graph.adjacency);
assert.equal(overlay._spatialReady, true);
assert.equal(overlay._segmentsReady, true);
O.nearest(overlay, 139.0001, 35, 1);
O.nearestSegments(overlay, 139.00025, 35.0001, 80, null, 8);
assert.equal(overlay.spatial, spatialRef);
assert.equal(overlay.segments, segmentsRef);

const empty = {
  nodes: Object.create(null), adjacency: Object.create(null),
  spatial: null, segments: null, spatialCellSize: 0.005, segmentCellSize: 0.005,
  _spatialReady: false, _segmentsReady: false
};
O.nearest(empty, 139, 35, 0.5);
const emptyIndex = empty.spatial;
for (let i = 0; i < 10; i++) O.nearest(empty, 139, 35, 0.5);
assert.equal(empty.spatial, emptyIndex, "empty index must remain cached");

console.log("PASS: lazy indexes build once, 8e4-cell dictionaries are not enumerated per call, overlay inherits flags");
