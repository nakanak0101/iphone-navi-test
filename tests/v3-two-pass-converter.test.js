"use strict";
const assert = require("node:assert/strict");
const { createV3StreamConverter, createV3TwoPassCounter, createV3TwoPassFiller } =
  require("../experiments/v3-two-pass-converter.js");
const CSR = require("../experiments/csr-graph.js");

const sample = {
  schemaVersion: 3, region: "chiba-test",
  nodes: {
    "100": { lon: 139.1234567, lat: 35.1234567 },
    "200": { lon: 139.2234567, lat: 35.2234567 },
    "300": { lon: 139.3234567, lat: 35.3234567 }
  },
  edges: [
    { from: "100", to: "200", km: 0.25, speed: 40.5, highway: "residential", name: "A", way_id: "777", oneway: true, bridge: "no", tunnel: "no", layer: "0", toll: false },
    { from: "200", to: "300", km: 0.50, speed: 50, highway: "primary", name: "B", way_id: "888", oneway: true, bridge: "yes", tunnel: "no", layer: "1", toll: true },
    { from: "200", to: "100", km: 0.25, speed: 40.5, highway: "residential", name: "A", way_id: "777", oneway: false, bridge: "no", tunnel: "yes", layer: "-1", toll: false }
  ],
  turnRestrictions: [
    { fromWay: "777", toWay: "888", viaNode: "200", kind: "no", restriction: "no_straight_on" },
    { fromWay: "888", toWay: "777", viaNode: "200", kind: "only", restriction: "only_u_turn" },
    { fromWay: "999", toWay: "777", viaNode: "200", kind: "no", restriction: "no_left_turn" }
  ],
  metadata: { source: "two-pass-test", note: "unicode 千葉" }
};

function feed(factory, bytes, sizes) {
  const converter = factory();
  let offset = 0, index = 0;
  while (offset < bytes.length) {
    const size = sizes[index++ % sizes.length];
    converter.push(bytes.subarray(offset, Math.min(bytes.length, offset + size)));
    offset += size;
  }
  return converter.finish();
}
function equalArray(a, b, label) {
  assert.equal(a.length, b.length, label + " length");
  for (let i = 0; i < a.length; i++) assert.equal(a[i], b[i], label + " at " + i);
}
function compareGraphs(a, b) {
  for (const key of ["nodeIds","lon","lat","edgeStart","edgeTo","km","speed","flags","highway","layer","name","way",
    "restrictionNodeIds","restrictionOffsets","restrictionFromWay","restrictionToWay","restrictionKind","restrictionUTurn"]) {
    equalArray(a[key], b[key], key);
  }
  assert.equal(a.nodeCount, b.nodeCount);
  assert.equal(a.edgeCount, b.edgeCount);
  assert.equal(a.wayCount, b.wayCount);
  assert.deepEqual(a.turnRestrictionStats, b.turnRestrictionStats);
  assert.deepEqual(a.metadata, b.metadata);
}
function routeParity(graph) {
  const reference = CSR.create(sample);
  const adapter = {
    nodeCount: graph.nodeCount, edgeCount: graph.edgeCount,
    offsets: graph.edgeStart, edgeTarget: graph.edgeTo,
    edgeLengthKm: graph.km, edgeSpeedKmh: graph.speed,
    edgeFlags: Uint16Array.from(graph.flags), edgeWay: graph.way,
    restrictionNodeIds: graph.restrictionNodeIds,
    restrictionOffsets: graph.restrictionOffsets,
    restrictionFromWay: graph.restrictionFromWay,
    restrictionToWay: graph.restrictionToWay,
    restrictionKind: graph.restrictionKind, restrictionUTurn: graph.restrictionUTurn
  };
  for (const [from,to,a,b] of [["100","200",0,1],["200","100",1,0],["200","300",1,2],["100","300",0,2]]) {
    for (const mode of ["shortest","fastest"]) for (const avoidTolls of [false,true]) {
      const expected = CSR.findPathTypedDijkstra(reference, from, to, mode, {avoidTolls});
      const actual = CSR.findPathTypedDijkstra(adapter, a, b, mode, {avoidTolls});
      assert.equal(actual === null, expected === null, "route reachability parity");
      if (expected) {
        assert(Math.abs(actual.cost - expected.cost) < 1e-8, "route cost parity");
        assert.equal(actual.edgePath.length, expected.edgePath.length);
      }
    }
  }
}

const json = JSON.stringify(sample);
const bytes = Buffer.from(json);
const onePass = feed(() => createV3StreamConverter({nodeBatch:2,edgeBatch:2}), bytes, [13,7,3]);
const plan = feed(() => createV3TwoPassCounter({nodeBatch:1,edgeBatch:1}), bytes, [1,2,5,11]);
assert.equal(plan.phase, "count-complete");
const twoPass = feed(() => createV3TwoPassFiller(plan,{nodeBatch:2,edgeBatch:1}), bytes, [257,31,5]);
compareGraphs(onePass, twoPass);
routeParity(twoPass);
assert.equal(twoPass.wayCount, 3, "reserved Way index 0 plus two real ways");
assert.equal(twoPass.turnRestrictionStats.seen, 3);
assert.equal(twoPass.turnRestrictionStats.compiled, 2);

// The second pass must be the same decompressed source, not merely have the
// same node/edge counts. Change one numeric value without changing byte length.
const changed = Buffer.from(bytes);
const needle = Buffer.from('"km":0.25');
const at = changed.indexOf(needle);
assert(at >= 0);
changed[at + needle.length - 2] = "6".charCodeAt(0);
const plan2 = feed(() => createV3TwoPassCounter(), bytes, [17,29]);
assert.throws(
  () => feed(() => createV3TwoPassFiller(plan2), changed, [23,41]),
  /source differs/
);

console.log("PASS: two-pass count/fill, different chunk boundaries, all typed-array parity, restrictions, metadata, route parity and replay-source guard");
