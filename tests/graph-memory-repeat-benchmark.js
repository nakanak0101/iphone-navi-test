"use strict";
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { performance } = require("node:perf_hooks");

const appDir = process.argv[2];
const count = Number(process.argv[3] || 100000);
const repeats = Number(process.argv[4] || 7);
if (!appDir) throw new Error("Usage: node --expose-gc graph-memory-repeat-benchmark.js <app-dir> [node-count] [repeats]");
if (!global.gc) throw new Error("Run with --expose-gc");
if (!Number.isSafeInteger(count) || count < 2) throw new RangeError("node-count must be >= 2");
if (!Number.isSafeInteger(repeats) || repeats < 3 || repeats > 25) throw new RangeError("repeats must be 3..25");

const context = { window: {}, Math, Map, Set, Object, Number, String, Array, Error };
vm.createContext(context);
vm.runInContext(fs.readFileSync(path.join(appDir, "js/osm-graph.js"), "utf8"), context);
const O = context.window.NaviOSMGraph;
if (!O || typeof O.toGraph !== "function" || typeof O.distanceKm !== "function") {
  throw new Error("NaviOSMGraph.toGraph/distanceKm is unavailable");
}

function makeInput() {
  const nodes = Object.create(null);
  const edges = [];
  for (let i = 0; i < count; i++) {
    nodes[String(i)] = {
      lon: 139 + i * 0.00001,
      lat: 35 + Math.sin(i / 200) * 0.00001
    };
  }
  for (let i = 0; i < count - 1; i++) {
    const a = nodes[String(i)], b = nodes[String(i + 1)];
    const km = O.distanceKm(a, b);
    edges.push(
      { from: String(i), to: String(i + 1), km, speed: 45, way_id: "synthetic-corridor" },
      { from: String(i + 1), to: String(i), km, speed: 45, way_id: "synthetic-corridor" }
    );
  }
  return { schemaVersion: 3, region: "repeat-memory-benchmark", nodes, edges,
    turnRestrictions: [], metadata: {} };
}

function summarize(values) {
  const sorted = values.slice().sort((a,b)=>a-b);
  const median = sorted[Math.floor(sorted.length / 2)];
  return {
    median: Number(median.toFixed(2)),
    min: Number(sorted[0].toFixed(2)),
    max: Number(sorted[sorted.length - 1].toFixed(2)),
    samples: sorted.map(v => Number(v.toFixed(2)))
  };
}

function run(mode) {
  global.gc();
  let raw = makeInput();
  global.gc();
  const before = process.memoryUsage().heapUsed;
  const start = performance.now();
  const graph = mode === "consume" ? O.toGraph(raw,{consume:true}) : O.toGraph(raw);
  const convertMs = performance.now() - start;
  if (mode === "consume") raw = null;
  global.gc();
  const retainedGraphHeapBytes = process.memoryUsage().heapUsed;
  const graphNodeCount = Object.keys(graph.nodes).length;
  const graphEdgeCount = Object.values(graph.adjacency).reduce((sum,list)=>sum+list.length,0);
  if (graphNodeCount !== count || graphEdgeCount !== (count-1)*2) {
    throw new Error(mode + " graph count mismatch: " + graphNodeCount + "/" + graphEdgeCount);
  }
  // Model the next allocations that happen after graph conversion. This is kept
  // separate from graph-only retention and is still only a synthetic host test.
  const poiLike = Array.from({length: 90540},(_,id)=>({id,name:"施設データサンプル",category:"shop",lon:139,lat:35}));
  const addressLike = Array.from({length:20000},(_,id)=>({id,address:"千葉県千葉市花見川区住所データサンプル"}));
  if (mode !== "consume") raw = null;
  global.gc();
  const retainedAfterLookupFixtures = process.memoryUsage().heapUsed;
  const result = {
    mode, nodes: graphNodeCount, directedEdges: graphEdgeCount,
    inputHeapAfterGcBytes: before,
    retainedGraphHeapBytes,
    retainedAfterLookupFixturesBytes: retainedAfterLookupFixtures,
    conversionMs: Number(convertMs.toFixed(2)),
    fixturePoiCount: poiLike.length,
    fixtureAddressCount: addressLike.length
  };
  // Drop references before the next run to avoid cross-sample retention.
  return result;
}

const results = { normal: [], consume: [] };
// Alternate order to reduce systematic bias from always running one mode first.
for (let i = 0; i < repeats; i++) {
  const order = i % 2 === 0 ? ["normal","consume"] : ["consume","normal"];
  for (const mode of order) {
    const sample = run(mode);
    results[mode].push(sample);
    global.gc();
  }
}
function summarizeField(mode, field) {
  return summarize(results[mode].map(x=>x[field]));
}
const output = {
  benchmark: "synthetic-schemaVersion-3-graph-conversion",
  runtime: { node: process.version, platform: process.platform, arch: process.arch },
  fixture: { nodes: count, directedEdges: (count-1)*2, repeats },
  normal: {
    retainedGraphHeapBytes: summarizeField("normal","retainedGraphHeapBytes"),
    retainedAfterLookupFixturesBytes: summarizeField("normal","retainedAfterLookupFixturesBytes"),
    conversionMs: summarizeField("normal","conversionMs")
  },
  consume: {
    retainedGraphHeapBytes: summarizeField("consume","retainedGraphHeapBytes"),
    retainedAfterLookupFixturesBytes: summarizeField("consume","retainedAfterLookupFixturesBytes"),
    conversionMs: summarizeField("consume","conversionMs")
  },
  deltas: {
    retainedGraphHeapMedianBytes:
      summarizeField("normal","retainedGraphHeapBytes").median -
      summarizeField("consume","retainedGraphHeapBytes").median,
    retainedAfterLookupMedianBytes:
      summarizeField("normal","retainedAfterLookupFixturesBytes").median -
      summarizeField("consume","retainedAfterLookupFixturesBytes").median
  },
  rawSamples: results,
  interpretation: "Host Node.js retained-heap samples after explicit GC only; not peak heap, RSS, Safari/WebKit memory, GPU/native memory, or iPhone evidence."
};
console.log(JSON.stringify(output,null,2));
