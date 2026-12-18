"use strict";
const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");

const sourcePath = process.argv[2];
if (!sourcePath) throw new Error("Usage: node gps-continuity-candidates.test.js <osm-graph.js>");

const context = { window: {}, Math, Number, String, Object, Array, Set, Map, Error };
vm.createContext(context);
vm.runInContext(fs.readFileSync(sourcePath, "utf8"), context, { filename: sourcePath });
const O = context.window.NaviOSMGraph;
assert(O && typeof O.nearestSegments === "function", "actual production nearestSegments must be loaded");

const size = 0.005;
const key = (lon, lat) => Math.floor(lon / size) + ":" + Math.floor(lat / size);
const nodes = Object.create(null);
const segments = Object.create(null);
function addNode(id, lon, lat) {
  nodes[id] = { id, lon, lat, x: lon, y: lat };
}
function addSegment({ id, way, from, to, lon1, lat1, lon2, lat2, layer = 0, bridge = "no", tunnel = "no" }) {
  addNode(from, lon1, lat1);
  addNode(to, lon2, lat2);
  const edge = { from, to, edgeIndex: id, km: 0.1, speed: 50, way_id: way, layer, bridge, tunnel };
  const segment = { from, to, edge };
  const cells = new Set();
  const minX = Math.floor(Math.min(lon1, lon2) / size);
  const maxX = Math.floor(Math.max(lon1, lon2) / size);
  const minY = Math.floor(Math.min(lat1, lat2) / size);
  const maxY = Math.floor(Math.max(lat1, lat2) / size);
  for (let x = minX - 1; x <= maxX + 1; x++) {
    for (let y = minY - 1; y <= maxY + 1; y++) cells.add(x + ":" + y);
  }
  for (const cell of cells) (segments[cell] || (segments[cell] = [])).push(segment);
}

// Three parallel carriageways, only ~11 m apart. Candidate ordering must stay visible;
// this test intentionally does not invent an unsupported heading/continuity tie-break.
addSegment({ id: 1, way: "road-west", from: "w0", to: "w1", lon1: 139.0000, lat1: 35.0000, lon2: 139.0100, lat2: 35.0000 });
addSegment({ id: 2, way: "road-center", from: "c0", to: "c1", lon1: 139.0000, lat1: 35.0001, lon2: 139.0100, lat2: 35.0001 });
addSegment({ id: 3, way: "road-east", from: "e0", to: "e1", lon1: 139.0000, lat1: 35.0002, lon2: 139.0100, lat2: 35.0002 });

// A bridge and a ground-level road cross in XY but have distinct vertical metadata.
addSegment({ id: 4, way: "ground-cross", from: "g0", to: "g1", lon1: 139.0049, lat1: 35.0020, lon2: 139.0051, lat2: 35.0020, layer: 0 });
addSegment({ id: 5, way: "bridge-cross", from: "b0", to: "b1", lon1: 139.0050, lat1: 35.0019, lon2: 139.0050, lat2: 35.0021, layer: 1, bridge: "yes" });

const graph = { nodes, segments, segmentCellSize: size };
function query(lon, lat, radius = 40, limit = 8) {
  return O.nearestSegments(graph, lon, lat, radius, null, limit);
}
function candidateWays(hits) {
  return hits.map(hit => String(hit.edge.way_id));
}
function metersPerLatDegree() { return 111320; }
function metersPerLonDegree(lat) { return 111320 * Math.cos(lat * Math.PI / 180); }
function jitterPoint(baseLon, baseLat, eastM, northM) {
  return {
    lon: baseLon + eastM / metersPerLonDegree(baseLat),
    lat: baseLat + northM / metersPerLatDegree()
  };
}

// Exact centerline: the matching way should be in candidates and ranked ahead of
// the two neighboring parallels by geometric distance.
const centerHits = query(139.005, 35.0001, 45, 8);
assert(centerHits.some(hit => hit.edge.way_id === "road-center"));
assert.equal(centerHits[0].edge.way_id, "road-center",
  "the centerline candidate should rank first when the measured point lies on it");

// Sequence with realistic small lateral noise. We record the best candidate only;
// any way change is measured, not silently corrected by this test.
const track = [
  jitterPoint(139.002, 35.0001, 0, 1),
  jitterPoint(139.003, 35.0001, 2, -2),
  jitterPoint(139.004, 35.0001, -3, 2),
  jitterPoint(139.005, 35.0001, 1, -1),
  jitterPoint(139.006, 35.0001, -2, 1),
  jitterPoint(139.007, 35.0001, 3, -2),
  jitterPoint(139.008, 35.0001, -1, 2)
];
const sequence = track.map(p => query(p.lon, p.lat, 45, 8));
assert(sequence.every(hits => hits.length > 0), "all jitter samples should return at least one candidate");
const bestWays = sequence.map(hits => String(hits[0].edge.way_id));
const candidateSets = sequence.map(candidateWays);
assert(bestWays.every(way => way === "road-center"),
  "small jitter around the centerline should not change the best geometric candidate");
assert(candidateSets.every(set => set.includes("road-center")),
  "the intended centerline must remain among candidates through the noisy sequence");

// At grade-separated crossings, nearestSegments returns geometry candidates. Confirm
// vertical metadata is retained for a future matcher; don't assume that it has already
// resolved the level based on GPS altitude, which is not part of this API.
const crossing = query(139.0050, 35.0020, 35, 8);
const ground = crossing.find(hit => hit.edge.way_id === "ground-cross");
const bridge = crossing.find(hit => hit.edge.way_id === "bridge-cross");
assert(ground && bridge, "both XY-crossing segments should be observable to the matcher");
assert.equal(ground.edge.layer, 0);
assert.equal(bridge.edge.layer, 1);
assert.equal(bridge.edge.bridge, "yes");


 
// Ambiguous midpoint between two parallel carriageways: the geometric API must
// expose both nearly-equal candidates. The caller, not nearestSegments(), must
// decide whether heading / prior-road continuity can disambiguate them.
const ambiguous = query(139.005, 35.00005, 45, 8);
const west = ambiguous.find(hit => hit.edge.way_id === "road-west");
const center = ambiguous.find(hit => hit.edge.way_id === "road-center");
assert(west && center, "an equidistant midpoint must retain both plausible carriageway candidates");
const separationM = Math.abs(west.distanceM - center.distanceM);
assert(Number.isFinite(west.distanceM) && Number.isFinite(center.distanceM), "both candidate distances must be finite: " + JSON.stringify({west,center}));
assert(separationM < 2.0, "midpoint candidates should be geometrically ambiguous within 2m; got " + separationM + " candidates=" + JSON.stringify({west,center}));
const ambiguousTop = String(ambiguous[0].edge.way_id);
assert(["road-west","road-center"].includes(ambiguousTop),
  "the top candidate should be one of the two equidistant carriageways");



// Heading-aware ranking: when both one-way directions share the same geometry,
// the actual candidate API should rank the edge consistent with the measured course.
const headingNodes = {
  h0: { id: "h0", lon: 139.0000, lat: 35.0100 },
  h1: { id: "h1", lon: 139.0100, lat: 35.0100 }
};
const headingEdgeEast = { from: "h0", to: "h1", edgeIndex: 10, km: 0.9, speed: 50, way_id: "two-way-road" };
const headingEdgeWest = { from: "h1", to: "h0", edgeIndex: 11, km: 0.9, speed: 50, way_id: "two-way-road" };
const headingSegmentEast = { from: "h0", to: "h1", edge: headingEdgeEast };
const headingSegmentWest = { from: "h1", to: "h0", edge: headingEdgeWest };
const headingCells = Object.create(null);
const headingCellKeys = new Set();
for (let x = Math.floor(139.0 / size) - 1; x <= Math.floor(139.01 / size) + 1; x++) {
  for (let y = Math.floor(35.01 / size) - 1; y <= Math.floor(35.01 / size) + 1; y++) {
    headingCellKeys.add(x + ":" + y);
  }
}
for (const cell of headingCellKeys) headingCells[cell] = [headingSegmentEast, headingSegmentWest];
const headingGraph = { nodes: headingNodes, segments: headingCells, segmentCellSize: size };
const eastHeadingHits = O.nearestSegments(headingGraph, 139.005, 35.0100, 25, 90, 4);
const westHeadingHits = O.nearestSegments(headingGraph, 139.005, 35.0100, 25, 270, 4);
assert.equal(eastHeadingHits[0].edge.from, "h0", "eastbound GPS heading ranks the eastbound directed edge first");
assert.equal(westHeadingHits[0].edge.from, "h1", "westbound GPS heading ranks the westbound directed edge first");

// Co-linear ground/bridge carriageways within 3 m must remain explicitly ambiguous.
// This is not silently resolved by heading alone; navigation may defer routing.
const gradeNodes = {
  g0: { id: "g0", lon: 139.0000, lat: 35.0200 },
  g1: { id: "g1", lon: 139.0100, lat: 35.0200 },
  h0: { id: "h0", lon: 139.0000, lat: 35.02001 },
  h1: { id: "h1", lon: 139.0100, lat: 35.02001 }
};
const gradeGround = { from: "g0", to: "g1", edge: { from: "g0", to: "g1", way_id: "ground-parallel", layer: 0, bridge: "no", tunnel: "no" } };
const gradeBridge = { from: "h0", to: "h1", edge: { from: "h0", to: "h1", way_id: "bridge-parallel", layer: 1, bridge: "yes", tunnel: "no" } };
const gradeCells = Object.create(null);
const gradeCellKeys = new Set();
for (let x = Math.floor(139.0 / size) - 1; x <= Math.floor(139.01 / size) + 1; x++) {
  for (let y = Math.floor(35.02 / size) - 1; y <= Math.floor(35.02001 / size) + 1; y++) {
    gradeCellKeys.add(x + ":" + y);
  }
}
for (const cell of gradeCellKeys) gradeCells[cell] = [gradeGround, gradeBridge];
const gradeGraph = { nodes: gradeNodes, segments: gradeCells, segmentCellSize: size };
const gradeHits = O.nearestSegments(gradeGraph, 139.005, 35.0200, 25, 90, 4);
const gradeGroundHit = gradeHits.find(hit => hit.edge.way_id === "ground-parallel");
const gradeBridgeHit = gradeHits.find(hit => hit.edge.way_id === "bridge-parallel");
assert(gradeGroundHit && gradeBridgeHit, "both near-coincident grade-separated ways remain visible");
assert.equal(gradeGroundHit.gradeAmbiguous, true, "ground candidate must be flagged ambiguous");
assert.equal(gradeBridgeHit.gradeAmbiguous, true, "bridge candidate must be flagged ambiguous");
assert.equal(gradeGroundHit.ambiguityReason, "overlapping-grade-separated-roads");

console.log(JSON.stringify({
  pass: true,
  implementation: "actual NaviOSMGraph.nearestSegments",
  sequenceSamples: sequence.length,
  bestWaySequence: bestWays,
  crossingCandidates: [ground.edge.way_id, bridge.edge.way_id],
  ambiguousMidpoint: { ways: ["road-west","road-center"], top: ambiguousTop, distanceDeltaM: separationM },
  note: "candidate stability only; no production temporal matcher or altitude-based grade separation is claimed"
}));
