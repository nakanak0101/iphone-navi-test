const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const appDir = process.argv[2];
if (!appDir) throw new Error("Usage: navigation-overlay-memory.test.js <app-dir>");

const context = { window: {}, Math, Map, Set, Object, Number, String, Array, Error, Infinity };
vm.createContext(context);
for (const file of ["js/osm-graph.js", "js/router.js", "js/navigation.js"]) {
  vm.runInContext(fs.readFileSync(appDir + "/" + file, "utf8"), context, { filename: file });
}
const Navigation = context.window.NaviNavigation;
const Router = context.window.NaviRouter;

const nodes = Object.create(null);
for (const [id, lon, lat] of [
  ["A", 139.000, 35.000], ["B", 139.001, 35.000], ["C", 139.002, 35.000]
]) nodes[id] = { id, lon, lat, x: lon, y: lat };
const edgeAB = {
  from: "A", to: "B", km: 1, speed: 40, way_id: "w1", edgeIndex: 0,
  name: "Route 1", highway: "primary", toll: false, bridge: "no", tunnel: "no", layer: 0
};
const edgeBC = {
  from: "B", to: "C", km: 1, speed: 40, way_id: "w2", edgeIndex: 1,
  name: "Route 2", highway: "primary", toll: false, bridge: "no", tunnel: "no", layer: 0
};
const adjacency = Object.create(null);
adjacency.A = [edgeAB];
adjacency.B = [edgeBC];
adjacency.C = [];
const base = { nodes, adjacency, turnRestrictions: [], region: "fixture" };
const beforeNodeKeys = Object.keys(base.nodes);
const beforeAdjacencyKeys = Object.keys(base.adjacency);
const beforeA = base.adjacency.A;
const beforeB = base.adjacency.B;
const start = [{
  edge: edgeAB, t: 0.25, lon: 139.00025, lat: 35, distanceM: 2, score: 2
}];
const goal = [{
  edge: edgeBC, t: 0.75, lon: 139.00175, lat: 35, distanceM: 3, score: 3
}];

const routed = Navigation.routeFromSnaps(base, start, goal, "fastest");
assert(routed, "overlay route should be found");
assert.deepEqual(Array.from(routed.result.path), ["__nav_start__", "B", "__nav_goal__"]);
assert.equal(routed.graph.nodes.A, base.nodes.A);
assert.equal(routed.graph.nodes.B, base.nodes.B);
assert.equal(routed.graph.nodes.C, base.nodes.C);
assert.equal(Object.getPrototypeOf(routed.graph), base);
assert.equal(Object.getPrototypeOf(routed.graph.nodes), base.nodes);
assert.equal(Object.getPrototypeOf(routed.graph.adjacency), base.adjacency);
assert.deepEqual(Object.keys(routed.graph.nodes).sort(), ["__nav_goal__", "__nav_start__"]);
assert.deepEqual(Object.keys(routed.graph.adjacency).sort(), ["B", "__nav_start__"]);\nassert.equal(routed.graph.adjacency.A, base.adjacency.A, "base adjacency A is inherited without copying");
assert.equal(routed.graph.adjacency.A, beforeA);
assert.notEqual(routed.graph.adjacency.B, beforeB,
  "only the goal-origin adjacency list is shadowed in the overlay");
assert.deepEqual(Object.keys(base.nodes), beforeNodeKeys);
assert.deepEqual(Object.keys(base.adjacency), beforeAdjacencyKeys);
assert.equal(base.adjacency.A, beforeA);
assert.equal(base.adjacency.B, beforeB);
assert.equal(base.nodes.__nav_start__, undefined);
assert.equal(base.nodes.__nav_goal__, undefined);
assert.equal(base.adjacency.__nav_start__, undefined);
assert.equal(Router.pathStats(routed.graph, routed.result).km, 1.5);
assert.equal(routed.result.edgePath.length, 2);
console.log("PASS: virtual route overlay inherits base graph maps; no full node/adjacency clone or base mutation");
