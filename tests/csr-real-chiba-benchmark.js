"use strict";

const fs = require("node:fs");
const crypto = require("node:crypto");
const vm = require("node:vm");
const assert = require("node:assert/strict");

const binaryPath = process.argv[2];
const manifestPath = process.argv[3];
const modulePath = process.argv[4] || "experiments/csr-graph.js";
if (!binaryPath || !manifestPath) {
  throw new Error("Usage: node --expose-gc csr-real-chiba-benchmark.js <chiba.csr> <chiba.csr.json> [csr-graph.js]");
}
if (!global.gc) throw new Error("Run with --expose-gc");

function memory(label) {
  const m = process.memoryUsage();
  const mib = n => Number((n / 1024 / 1024).toFixed(1));
  return {
    stage: label,
    rssMiB: mib(m.rss),
    heapUsedMiB: mib(m.heapUsed),
    heapTotalMiB: mib(m.heapTotal),
    externalMiB: mib(m.external),
    arrayBuffersMiB: mib(m.arrayBuffers)
  };
}

const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
let file = fs.readFileSync(binaryPath);
assert.equal(file.byteLength, manifest.fileBytes, "CSR binary byte length must match its manifest");
const digest = crypto.createHash("sha256").update(file).digest("hex");
assert.equal(digest, manifest.sha256, "CSR binary SHA-256 must match its manifest");

let backing;
if (file.byteOffset === 0 && file.byteLength === file.buffer.byteLength) {
  backing = file.buffer;
} else {
  backing = file.buffer.slice(file.byteOffset, file.byteOffset + file.byteLength);
}
file = null;
global.gc();
const fileMemory = memory("real NAVICSR1 ArrayBuffer before typed-array load");

const sandbox = { window: {}, Math, Map, Set, Object, Number, String, Array, Error, URL, Promise };
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(modulePath, "utf8"), sandbox, { filename: modulePath });
const CSR = sandbox.window.NaviCSRGraph;
assert(CSR && typeof CSR.loadBinary === "function", "production CSR loader must expose loadBinary");

const loadStart = process.hrtime.bigint();
const graph = CSR.loadBinary(backing);
const loadMs = Number((process.hrtime.bigint() - loadStart) / 1000000n);
global.gc();
const loadedMemory = memory("NAVICSR1 typed-array graph after GC");

const summary = CSR.validateBinaryGraph(graph);
assert.equal(summary.nodeCount, manifest.nodes);
assert.equal(summary.edgeCount, manifest.directedEdges);
assert.equal(summary.restrictionCount, manifest.turnRowsCompiled);
assert.equal(summary.byteLength, manifest.payloadBytes);
assert.strictEqual(graph.lonE7.buffer, backing, "coordinate arrays must share the original binary buffer");
assert.strictEqual(graph.edgeTarget.buffer, backing, "edge arrays must share the original binary buffer");
assert.strictEqual(graph.edgeWay.buffer, backing, "way index must share the original binary buffer");

function nearestNode(lon, lat) {
  const targetLat = lat * Math.PI / 180;
  const cosLat = Math.cos(targetLat);
  let best = -1, bestDistance = Infinity;
  for (let i = 0; i < graph.nodeCount; i++) {
    const dx = (graph.lonE7[i] / 1e7 - lon) * cosLat;
    const dy = graph.latE7[i] / 1e7 - lat;
    const distance = dx * dx + dy * dy;
    if (distance < bestDistance) {
      bestDistance = distance;
      best = i;
    }
  }
  return {
    node: best,
    distanceMeters: Math.round(Math.sqrt(bestDistance) * 111320)
  };
}

// Chiba Station -> Kaihin-Makuhari Station, snapped to the nearest road nodes.
const start = nearestNode(140.1146493, 35.6126374);
const goal = nearestNode(140.0422195, 35.6493429);
assert(start.node >= 0 && goal.node >= 0);
const routeStart = process.hrtime.bigint();
const route = CSR.findPathTypedDijkstra(graph, start.node, goal.node, "shortest", {
  maxVisitedStates: Math.min(graph.edgeCount, 1000000)
});
const routeMs = Number((process.hrtime.bigint() - routeStart) / 1000000n);
assert(route && !route.searchBudgetExceeded && Array.isArray(route.edgePath) && route.edgePath.length > 0,
  "experimental CSR graph must find a Chiba Station to Kaihin-Makuhari road path");
const afterRoute = memory("NAVICSR1 graph after route search");

console.log(JSON.stringify({
  pass: true,
  format: manifest.format,
  schemaVersion: manifest.schemaVersion,
  region: manifest.region,
  fileBytes: manifest.fileBytes,
  sha256: digest,
  manifestNodes: manifest.nodes,
  loadedNodes: graph.nodeCount,
  manifestDirectedEdges: manifest.directedEdges,
  loadedDirectedEdges: graph.edgeCount,
  restrictionRowsInCSR: graph.restrictionCount,
  restrictionRowsInSource: manifest.turnRelationsSeen,
  loadMs,
  routeMs,
  route: {
    fromDenseNode: start.node,
    toDenseNode: goal.node,
    snapDistanceMeters: { start: start.distanceMeters, goal: goal.distanceMeters },
    edgeCount: route.edgePath.length,
    km: Number(route.km.toFixed(2)),
    minutes: Number(route.minutes.toFixed(1)),
    visitedStates: route.visited
  },
  memory: [fileMemory, loadedMemory, afterRoute],
  typedArraysZeroCopy: true,
  limitations: manifest.limitations
}, null, 2));
