const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { performance } = require("node:perf_hooks");

const appDir = process.argv[2];
const count = Number(process.argv[3] || 100000);
if (!appDir) throw new Error("Usage: node --expose-gc graph-memory-benchmark.js <app-dir> [node-count]");
if (!global.gc) throw new Error("Run with --expose-gc so each measurement starts after garbage collection");

const context = { window: {}, Math, Map, Set, Object, Number, String, Array, Error };
vm.createContext(context);
vm.runInContext(fs.readFileSync(path.join(appDir, "js/osm-graph.js"), "utf8"), context);
const O = context.window.NaviOSMGraph;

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
  return {
    schemaVersion: 3,
    region: "memory-benchmark",
    nodes,
    edges,
    turnRestrictions: [],
    metadata: {}
  };
}

function measure(mode) {
  global.gc();
  let raw = makeInput();
  global.gc();
  const before = process.memoryUsage().heapUsed;
  const graphStart = performance.now();
  const graph = mode === "consume" ? O.toGraph(raw, { consume: true }) : O.toGraph(raw);
  const graphBuildMs = performance.now() - graphStart;
  if (mode === "consume") raw = null;
  global.gc();
  const afterGraph = process.memoryUsage().heapUsed;

  // Approximate the next app startup stage: regional POI and address indexes.
  const pois = Array.from({ length: 90540 }, (_, id) => ({
    id, name: "施設データサンプル", category: "shop", lon: 139, lat: 35
  }));
  const addresses = Array.from({ length: 20000 }, (_, id) => ({
    id, address: "千葉県千葉市花見川区住所データサンプル"
  }));
  if (mode !== "consume") raw = null;
  global.gc();
  const afterPoiAddress = process.memoryUsage().heapUsed;

  const result = {
    mode,
    nodes: count,
    directedEdges: (count - 1) * 2,
    graphBuildMs: Number(graphBuildMs.toFixed(2)),
    heapBefore: before,
    heapAfterGraph: afterGraph,
    heapAfterPoiAddress: afterPoiAddress,
    graphNodeCount: Object.keys(graph.nodes).length,
    poiCount: pois.length,
    addressCount: addresses.length,
    maxRssKb: process.resourceUsage().maxRSS
  };
  return result;
}

const normal = measure("normal");
global.gc();
const consume = measure("consume");
const saved = normal.heapAfterGraph - consume.heapAfterGraph;
const percent = normal.heapAfterGraph > 0 ? saved / normal.heapAfterGraph * 100 : 0;
console.log("Synthetic graph startup heap comparison (informational; not iPhone memory evidence):");
console.log(JSON.stringify({
  normal,
  consume,
  retainedHeapDeltaBytes: saved,
  retainedHeapReductionPercent: Number(percent.toFixed(2))
}, null, 2));
