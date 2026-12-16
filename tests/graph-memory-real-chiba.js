"use strict";

const fs = require("node:fs");
const zlib = require("node:zlib");
const vm = require("node:vm");
const assert = require("node:assert/strict");

const appDir = process.argv[2];
const routingPath = process.argv[3];
const reportPath = process.argv[4];
if (!appDir || !routingPath || !reportPath) {
  throw new Error("Usage: node --expose-gc graph-memory-real-chiba.js <app-dir> <routing.json.gz> <build-report.json>");
}
if (!global.gc) throw new Error("Run with --expose-gc");

function mem(label) {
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

const report = JSON.parse(fs.readFileSync(reportPath, "utf8"));
const compressed = fs.readFileSync(routingPath);
const expanded = zlib.gunzipSync(compressed);
const prefix = expanded.subarray(0, 4096).toString("utf8");
assert.match(prefix, /"schemaVersion"\s*:\s*3(?:,|\s)/, "routing input must remain schemaVersion 3");
const expandedBytes = expanded.byteLength;
let jsonText = expanded.toString("utf8");
let raw = JSON.parse(jsonText);
jsonText = null;
mem("after JSON.parse (before GC)");
global.gc();
const parsedMemory = mem("parsed JSON after GC");

assert.equal(raw.schemaVersion, 3);
assert.equal(raw.region, "chiba");
assert.equal(raw.edges.length, report.directedEdges, "raw edge count must match build report");
let rawNodes = 0;
for (const id in raw.nodes) if (Object.prototype.hasOwnProperty.call(raw.nodes, id)) rawNodes++;
assert.equal(rawNodes, report.nodes, "raw node count must match build report");

const context = {
  window: {},
  Math, Map, Set, Object, Number, String, Array, Error, URL, Promise
};
vm.createContext(context);
for (const file of ["js/osm-graph.js", "js/router.js"]) {
  vm.runInContext(fs.readFileSync(appDir + "/" + file, "utf8"), context, { filename: file });
}
const O = context.window.NaviOSMGraph;
const R = context.window.NaviRouter;
assert(O && R, "production graph and router modules must load");

const convertStart = process.hrtime.bigint();
const graph = O.toGraph(raw, { consume: true });
const conversionMs = Number((process.hrtime.bigint() - convertStart) / 1000000n);
assert.equal(raw.nodes, null, "consume mode must release the source node dictionary");
assert.equal(raw.edges, null, "consume mode must release the source edge array");
assert.equal(graph.region, "chiba");
assert.equal(Number(graph.metadata?.restrictionRelationsFound || 0), Number(report.restrictionRelationsFound || 0));
assert.equal(Number(graph.metadata?.turnRestrictionsCompiled || graph.turnRestrictions?.length || 0),
  Number(report.turnRestrictionsCompiled || graph.turnRestrictions?.length || 0));

raw = null;
global.gc();
const graphMemory = mem("graph after consume-mode conversion and GC");

let nodeCount = 0;
for (const id in graph.nodes) if (Object.prototype.hasOwnProperty.call(graph.nodes, id)) nodeCount++;
let edgeCount = 0, sampleFrom = null, sampleEdge = null;
for (const id in graph.adjacency) {
  if (!Object.prototype.hasOwnProperty.call(graph.adjacency, id)) continue;
  const list = graph.adjacency[id];
  edgeCount += list.length;
  if (sampleFrom === null && list.length) {
    sampleFrom = id;
    sampleEdge = list[0];
  }
}
assert.equal(nodeCount, report.nodes, "converted graph node count must match build report");
assert.equal(edgeCount, report.directedEdges, "converted graph directed edge count must match build report");
assert(sampleFrom !== null && sampleEdge, "converted graph must contain traversable edges");

const route = R.findPath(graph, sampleFrom, String(sampleEdge.to), "shortest");
assert(route && Array.isArray(route.path) && route.path.length >= 2,
  "the production router must find a path on the real Chiba graph");
const origin = graph.nodes[sampleFrom];
const nearby = O.nearestSegments(graph, origin.lon, origin.lat, 250, null, 8);
assert(Array.isArray(nearby) && nearby.length > 0,
  "the production spatial index must find nearby Chiba road segments");

console.log(JSON.stringify({
  pass: true,
  region: graph.region,
  schemaVersion: 3,
  routingCompressedBytes: compressed.byteLength,
  routingExpandedBytes: expandedBytes,
  reportedNodes: report.nodes,
  convertedNodes: nodeCount,
  reportedDirectedEdges: report.directedEdges,
  convertedDirectedEdges: edgeCount,
  turnRestrictions: graph.turnRestrictions.length,
  graphConversionMs: conversionMs,
  memory: [parsedMemory, graphMemory],
  smokeRoute: { from: sampleFrom, to: String(sampleEdge.to), pathNodes: route.path.length },
  spatialLookupHits: nearby.length
}, null, 2));
