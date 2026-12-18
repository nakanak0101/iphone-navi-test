"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const { performance } = require("node:perf_hooks");

const routerPath = process.argv[2];
if (!routerPath) throw new Error("Usage: node production-router-long-distance.test.js <router.js>");

const context = { window: {}, Math, Map, Set, Object, Number, String, Array, Error };
vm.createContext(context);
vm.runInContext(fs.readFileSync(routerPath, "utf8"), context, { filename: routerPath });
const Router = context.window.NaviRouter;
assert(Router && typeof Router.findPath === "function", "load actual NaviRouter.findPath");

function distanceKm(a, b) {
  const r = 6371.0088;
  const p1 = a.lat * Math.PI / 180, p2 = b.lat * Math.PI / 180;
  const dp = (b.lat - a.lat) * Math.PI / 180, dl = (b.lon - a.lon) * Math.PI / 180;
  const x = Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
  return 2 * r * Math.asin(Math.sqrt(x));
}

function makeDirectedChain(nodeCount) {
  const nodes = Object.create(null);
  const adjacency = Object.create(null);
  for (let i = 0; i < nodeCount; i++) {
    nodes[String(i)] = { id: String(i), lon: 139 + i * 0.00001, lat: 35 };
    adjacency[String(i)] = [];
  }
  let totalKm = 0;
  for (let i = 0; i < nodeCount - 1; i++) {
    const from = String(i), to = String(i + 1);
    const km = distanceKm(nodes[from], nodes[to]);
    totalKm += km;
    adjacency[from].push({
      from, to, km, speed: 60, way_id: "long-corridor", edgeIndex: i,
      highway: "primary", toll: false
    });
  }
  return { nodes, adjacency, turnRestrictions: [], expectedKm: totalKm };
}

function makeGrid(width, height) {
  const nodes = Object.create(null), adjacency = Object.create(null);
  const key = (x, y) => x + "," + y;
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const id = key(x, y);
      nodes[id] = { id, lon: 139 + x * 0.001, lat: 35 + y * 0.001 };
      adjacency[id] = [];
    }
  }
  function addBoth(x1, y1, x2, y2, road, speed, factor, toll) {
    const a = key(x1, y1), b = key(x2, y2);
    const km = distanceKm(nodes[a], nodes[b]) * factor;
    adjacency[a].push({ from: a, to: b, km, speed, way_id: road, highway: road, toll });
    adjacency[b].push({ from: b, to: a, km, speed, way_id: road, highway: road, toll });
  }
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      if (x + 1 < width) addBoth(x, y, x + 1, y, "row-" + y, 25 + ((x + y) % 4) * 10, 1 + ((x * 3 + y) % 5) * 0.08, (x > 0 && y > 0 && ((x * 3 + y * 5) % 17 === 0)));
      if (y + 1 < height) addBoth(x, y, x, y + 1, "col-" + x, 30 + ((x + y * 2) % 5) * 8, 1 + ((x + y * 2) % 4) * 0.07, (x > 0 && y > 0 && ((x * 7 + y * 2) % 19 === 0)));
    }
  }
  return { nodes, adjacency, turnRestrictions: [] };
}

function dijkstra(graph, start, goal, mode, opts = {}) {
  const dist = new Map([[start, 0]]);
  const done = new Set();
  while (true) {
    let current = null, best = Infinity;
    for (const [node, value] of dist) {
      if (!done.has(node) && value < best) { best = value; current = node; }
    }
    if (current === null) return Infinity;
    if (current === goal) return best;
    done.add(current);
    for (const edge of graph.adjacency[current] || []) {
      if (opts.avoidTolls && edge.toll) continue;
      const cost = mode === "shortest" ? edge.km : edge.km / Math.max(5, edge.speed || 25) * 60;
      const next = best + cost;
      if (next < (dist.get(edge.to) ?? Infinity)) dist.set(edge.to, next);
    }
  }
}

// Long linear OD: the exact production A* must traverse a long directed path.
const chain = makeDirectedChain(15000);
const prepareStart = performance.now();
Router.prepareGraph(chain);
const prepareMs = performance.now() - prepareStart;
assert(chain._heuristicBounds, "prepareGraph caches A* heuristic bounds on the graph");

const routeStart = performance.now();
const chainResult = Router.findPath(chain, "0", "14999", "shortest");
const routeMs = performance.now() - routeStart;
assert(chainResult, "long directed chain is reachable");
assert.equal(chainResult.path.length, 15000);
assert.equal(chainResult.edgePath.length, 14999);
assert.equal(chainResult.path[0], "0");
assert.equal(chainResult.path.at(-1), "14999");
assert(Math.abs(chainResult.cost - chain.expectedKm) < 1e-7);
assert(chainResult.visited > 0 && chainResult.visited <= 15000);
assert.equal(Router.findPath(chain, "14999", "0", "shortest"), null,
  "one-way direction must remain respected on a long route");

// Dense directed grid: compare the actual production router against an independent
// node-based Dijkstra oracle for both objective modes and a toll-avoiding option.
const grid = makeGrid(14, 14);
const cases = [
  { start: "0,0", goal: "13,13", mode: "shortest", opts: {} },
  { start: "13,0", goal: "0,13", mode: "shortest", opts: {} },
  { start: "0,13", goal: "13,0", mode: "fastest", opts: {} },
  { start: "0,0", goal: "13,13", mode: "fastest", opts: { avoidTolls: true } },
  { start: "13,13", goal: "0,0", mode: "fastest", opts: { avoidTolls: true } }
];
const gridResults = [];
for (const item of cases) {
  const expected = dijkstra(grid, item.start, item.goal, item.mode, item.opts);
  const actual = Router.findPath(grid, item.start, item.goal, item.mode, item.opts);
  assert(actual, "grid OD should be reachable: " + JSON.stringify(item));
  assert(Math.abs(actual.cost - expected) <= Math.max(1e-8, Math.abs(expected) * 1e-9),
    "A* cost must match independent Dijkstra: " + JSON.stringify({ item, actual: actual.cost, expected }));
  gridResults.push({
    ...item,
    cost: actual.cost,
    visited: actual.visited,
    pathNodes: actual.path.length,
    edgeCount: actual.edgePath.length
  });
}

// A synchronous graph walk cannot be interrupted by a user action while it is
// executing on the main thread. Keep this as an explicit capability observation.
const source = fs.readFileSync(routerPath, "utf8");
const supportsAbortSignal = /AbortSignal|signal\.aborted/.test(source);
const supportsVisitBudget = /maxVisited|maxExpanded|visitBudget|stateBudget/.test(source);

console.log(JSON.stringify({
  pass: true,
  runtime: { node: process.version, platform: process.platform, arch: process.arch },
  productionRouter: routerPath,
  longDirectedChain: {
    nodes: 15000,
    directedEdges: 14999,
    expectedKm: chain.expectedKm,
    actualCost: chainResult.cost,
    visitedStates: chainResult.visited,
    prepareGraphMs: Number(prepareMs.toFixed(2)),
    findPathMs: Number(routeMs.toFixed(2))
  },
  gridDifferentialCases: gridResults,
  capabilities: {
    functionIsSynchronous: true,
    explicitAbortSignalSupport: supportsAbortSignal,
    explicitVisitBudgetSupport: supportsVisitBudget,
    note: "No user-triggered interruption is possible while synchronous findPath is running; no abort or visit limit is asserted as supported."
  }
}, null, 2));
