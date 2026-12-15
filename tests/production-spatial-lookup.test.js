"use strict";
const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const sourcePath = process.argv[2];
if (!sourcePath) throw new Error("Usage: node production-spatial-lookup.test.js <osm-graph.js>");

const context = { window: {}, Math, Number, String, Object, Array, Set, Map, Error };
vm.createContext(context);
vm.runInContext(fs.readFileSync(sourcePath, "utf8"), context, { filename: sourcePath });
const O = context.window.NaviOSMGraph;
assert(O && typeof O.nearest === "function" && typeof O.nearestSegments === "function",
  "actual production nearest and nearestSegments functions must be loaded");

const size = 0.005;
const baseX = 27600;
const baseY = 6900;
const nodes = Object.create(null);
const spatial = Object.create(null);
const segments = Object.create(null);
const segmentA = { id: "segment-A", lon: 139.0000, lat: 35.0000, x: 139.0000, y: 35.0000 };
const segmentB = { id: "segment-B", lon: 139.0010, lat: 35.0000, x: 139.0010, y: 35.0000 };
nodes[segmentA.id] = segmentA;
nodes[segmentB.id] = segmentB;
const edge = { from: segmentA.id, to: segmentB.id, edgeIndex: -1, km: 0.091, speed: 40,
  way_id: "perf-fixture", layer: 0, bridge: "no", tunnel: "no" };
const segment = { from: segmentA.id, to: segmentB.id, edge };

for (let x = 0; x < 400; x++) {
  for (let y = 0; y < 200; y++) {
    const id = "n-" + x + "-" + y;
    const lon = (baseX + x + 0.5) * size;
    const lat = (baseY + y + 0.5) * size;
    nodes[id] = { id, lon, lat, x: lon, y: lat };
    const key = (baseX + x) + ":" + (baseY + y);
    spatial[key] = [id];
    segments[key] = [segment];
  }
}
const graph = { nodes, spatial, spatialCellSize: size, segments, segmentCellSize: size };

const query = { lon: 139.0005, lat: 35.0001 };
const nearestWarm = O.nearest(graph, query.lon, query.lat, 3);
const segmentWarm = O.nearestSegments(graph, query.lon, query.lat, 80, null, 8);
assert(nearestWarm && nearestWarm.id, "production nearest returns a node");
assert(segmentWarm.length > 0 && segmentWarm[0].edge.way_id === "perf-fixture",
  "production nearestSegments returns the local segment");

function benchmark(fn, count) {
  const start = process.hrtime.bigint();
  for (let i = 0; i < count; i++) fn();
  return Number(process.hrtime.bigint() - start) / 1e6 / count;
}
for (let i = 0; i < 100; i++) {
  O.nearest(graph, query.lon, query.lat, 3);
  O.nearestSegments(graph, query.lon, query.lat, 80, null, 8);
}
const nearestAvgMs = benchmark(() => O.nearest(graph, query.lon, query.lat, 3), 1000);
const nearestSegmentsAvgMs = benchmark(() => O.nearestSegments(graph, query.lon, query.lat, 80, null, 8), 1000);
assert(nearestAvgMs < 1, "production nearest mean must remain <1ms, got " + nearestAvgMs);
assert(nearestSegmentsAvgMs < 1,
  "production nearestSegments mean must remain <1ms, got " + nearestSegmentsAvgMs);

console.log(JSON.stringify({
  pass: true,
  implementation: "actual NaviOSMGraph.nearest + nearestSegments",
  indexedCells: Object.keys(spatial).length,
  lookupCallsPerFunction: 1000,
  nearestAvgMs,
  nearestSegmentsAvgMs
}));
