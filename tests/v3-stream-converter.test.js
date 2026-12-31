"use strict";
const assert = require("node:assert/strict");
const zlib = require("node:zlib");
const { createV3StreamConverter } = require("../experiments/v3-stream-converter.js");
const CSR = require("../experiments/csr-graph.js");

const sample = {
  schemaVersion: 3,
  region: "chiba-test",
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
  metadata: { source: "unit-test", note: "quotes \" and unicode 千葉" }
};

function feedInChunks(bytes, sizes) {
  const converter = createV3StreamConverter({ nodeBatch: 2, edgeBatch: 2 });
  let offset = 0, i = 0;
  while (offset < bytes.length) {
    const size = sizes[i++ % sizes.length];
    converter.push(bytes.subarray(offset, Math.min(bytes.length, offset + size)));
    offset += size;
  }
  return converter.finish();
}

function exact(a, b, label) {
  assert.equal(a.length, b.length, label + " length");
  for (let i = 0; i < a.length; i++) assert.equal(a[i], b[i], label + " at " + i);
}

function routeParity(streamGraph) {
  const reference = CSR.create(sample);
  const converted = {
    nodeCount: streamGraph.nodeCount,
    edgeCount: streamGraph.edgeCount,
    offsets: streamGraph.edgeStart,
    edgeTarget: streamGraph.edgeTo,
    edgeLengthKm: streamGraph.km,
    edgeSpeedKmh: streamGraph.speed,
    edgeFlags: Uint16Array.from(streamGraph.flags),
    edgeWay: streamGraph.way,
    restrictionNodeIds: streamGraph.restrictionNodeIds,
    restrictionOffsets: streamGraph.restrictionOffsets,
    restrictionFromWay: streamGraph.restrictionFromWay,
    restrictionToWay: streamGraph.restrictionToWay,
    restrictionKind: streamGraph.restrictionKind,
    restrictionUTurn: streamGraph.restrictionUTurn
  };
  for (const [fromExternal, toExternal, fromDense, toDense] of [
    ["100", "200", 0, 1],
    ["200", "100", 1, 0],
    ["200", "300", 1, 2],
    ["100", "300", 0, 2]
  ]) {
    for (const mode of ["shortest", "fastest"]) {
      for (const avoidTolls of [false, true]) {
        const options = { avoidTolls };
        const expected = CSR.findPathTypedDijkstra(reference, fromExternal, toExternal, mode, options);
        const actual = CSR.findPathTypedDijkstra(converted, fromDense, toDense, mode, options);
        assert.equal(actual === null, expected === null,
          "streamed route reachability differs for " + fromExternal + " -> " + toExternal);
        if (expected) {
          assert(Math.abs(actual.cost - expected.cost) < 1e-8,
            "streamed route cost differs for " + fromExternal + " -> " + toExternal);
          assert.equal(actual.edgePath.length, expected.edgePath.length);
        }
      }
    }
  }
}


const json = JSON.stringify(sample);
for (const sizes of [[1], [2, 3, 5, 7, 11], [31, 257, 1024]]) {
  const graph = feedInChunks(Buffer.from(json), sizes);
  assert.equal(graph.nodeCount, 3);
  assert.equal(graph.edgeCount, 3);
  assert.equal(graph.wayCount, 3, "reserved way 0 plus two real ways");
  exact(graph.nodeIds, [100, 200, 300], "node IDs");
  exact(graph.lon, [1391234567, 1392234567, 1393234567], "longitude E7");
  exact(graph.lat, [351234567, 352234567, 353234567], "latitude E7");
  exact(graph.edgeStart, [0, 1, 3, 3], "CSR offsets");
  exact(graph.edgeTo, [1, 2, 0], "edge target");
  exact(graph.way, [1, 2, 1], "way index with reserved zero");
  exact(graph.flags, [0, 3, 4], "edge flags");
  exact(graph.layer, [0, 1, -1], "layer");
  assert.equal(graph.names[1], "A");
  assert.equal(graph.names[2], "B");
  assert.equal(graph.metadata.note, "quotes \" and unicode 千葉");
  routeParity(graph);
  assert.equal(graph.turnRestrictionStats.seen, 3);
  assert.equal(graph.turnRestrictionStats.compiled, 2);
  assert.equal(graph.turnRestrictionStats.skipped.fromWayMissing, 1);
  exact(graph.restrictionNodeIds, [1], "restricted node IDs");
  exact(graph.restrictionOffsets, [0, 2], "restriction offsets");
  exact(graph.restrictionFromWay, [1, 2], "restriction from way");
  exact(graph.restrictionToWay, [2, 1], "restriction to way");
  exact(graph.restrictionKind, [0, 1], "restriction kinds");
  exact(graph.restrictionUTurn, [0, 1], "restriction u-turn flags");
}

// Prove the module does not depend on Node's Buffer global.
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync(require.resolve("../experiments/v3-stream-converter.js"), "utf8");
assert(!/\bBuffer\b/.test(source), "browser converter must not reference Buffer");

// A browser-like VM with no Buffer or require must be able to load the script.
const browser = { TextDecoder, Uint8Array, Float64Array, Int32Array, Uint32Array,
  Float32Array, Uint8Array, Int8Array, Map, Set, Object, Number, Math, JSON, String, RegExp,
  RangeError, TypeError, Error };
browser.globalThis = browser;
vm.runInNewContext(source, browser, { filename: "v3-stream-converter.js" });
assert.equal(typeof browser.NaviV3Stream.createV3StreamConverter, "function");

console.log("PASS: streamed schema-v3 parser chunk boundaries, reserved Way ID, typed CSR arrays, restrictions, metadata, and Buffer-free browser loading");
