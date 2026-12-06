const { spawnSync } = require("node:child_process");
const path = require("node:path");

const appDir = process.argv[2];
if (process.argv[2] === "--worker") {
  const mode = process.argv[3];
  const n = Number(process.argv[4] || 100000);
  const workerAppDir = process.argv[5];
  if (!workerAppDir) throw new Error("worker app directory is required");
  const vm = require("node:vm");
  const fs = require("node:fs");
  if (!["normal", "consume"].includes(mode)) throw new Error("mode must be normal or consume");
  const context = { window: {}, Math, Map, Set, Object, Number, String, Array, Error };
  vm.createContext(context);
  vm.runInContext(fs.readFileSync(path.join(workerAppDir, "js/osm-graph.js"), "utf8"), context);
  const O = context.window.NaviOSMGraph;

  function createInput() {
    const nodes = Object.create(null);
    const edges = [];
    for (let i = 0; i < n; i++) {
      nodes[String(i)] = {
        lon: 139 + i * 0.00001,
        lat: 35 + Math.sin(i / 200) * 0.00001
      };
    }
    for (let i = 0; i < n - 1; i++) {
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

  let raw = createInput();
  if (global.gc) global.gc();
  const before = process.memoryUsage().heapUsed;
  const graph = mode === "consume" ? O.toGraph(raw, { consume: true }) : O.toGraph(raw);
  if (mode === "consume") raw = null;
  const afterGraph = (() => {
    if (global.gc) global.gc();
    return process.memoryUsage().heapUsed;
  })();

  // Approximate the app's next step: load the regional POI and address indexes.
  const pois = Array.from({ length: 90540 }, (_, id) => ({
    id, name: "施設データサンプル", category: "shop", lon: 139, lat: 35
  }));
  const addresses = Array.from({ length: 20000 }, (_, id) => ({
    id, address: "千葉県千葉市花見川区住所データサンプル"
  }));
  if (mode !== "consume") raw = null;
  if (global.gc) global.gc();
  const afterIndexes = process.memoryUsage().heapUsed;

  process.stdout.write(JSON.stringify({
    mode, nodes: n, directedEdges: (n - 1) * 2,
    heapBefore: before,
    heapAfterGraph: afterGraph,
    heapAfterPoiAddress: afterIndexes,
    graphNodeCount: Object.keys(graph.nodes).length,
    poiCount: pois.length,
    addressCount: addresses.length,
    maxRssKb: process.resourceUsage().maxRSS
  }));
}

if (!appDir) throw new Error("Usage: node graph-memory-benchmark.js <app-dir> [node-count]");
const count = Number(process.argv[3] || 100000);
function run(mode) {
  const result = spawnSync(process.execPath, [
    "--expose-gc", __filename, "--worker", mode, String(count), appDir
  ], { encoding: "utf8", maxBuffer: 1024 * 1024 });
  if (result.status !== 0) {
    throw new Error(mode + " benchmark failed: " + (result.stderr || result.stdout));
  }
  return JSON.parse(result.stdout);
}
const normal = run("normal");
const consume = run("consume");
const saved = normal.heapAfterGraph - consume.heapAfterGraph;
const pct = normal.heapAfterGraph > 0 ? (saved / normal.heapAfterGraph) * 100 : 0;
console.log("Synthetic graph startup heap comparison (informational; not iPhone memory evidence):");
console.log(JSON.stringify({ normal, consume, retainedHeapDeltaBytes: saved, retainedHeapReductionPercent: Number(pct.toFixed(2)) }, null, 2));
