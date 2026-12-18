"use strict";
const assert = require("node:assert/strict");
const vm = require("node:vm");

const nodes = Object.create(null);
const adjacency = Object.create(null);
nodes.A = { id: "A", lon: 139, lat: 35 };
nodes.B = { id: "B", lon: 139.1, lat: 35 };
adjacency.A = [{ to: "B", km: 1, speed: 30 }];
adjacency.B = [];
const prepareGraphCalls = [];
const graph = {
  nodes,
  adjacency,
  maxSpeedKmh: 80,
  heuristicScale: 0.75,
  prepareGraph(candidate) {
    prepareGraphCalls.push(candidate);
    assert.strictEqual(Object.getPrototypeOf(candidate), graph);
    assert.strictEqual(candidate.nodes.A, nodes.A);
    assert.strictEqual(candidate.adjacency.A, adjacency.A);
    return candidate.heuristicScale;
  }
};

function routeFromSnaps(graph, starts, goals) {
  // Keep the regional graph shared; only virtual endpoints are own properties.
  const nodes = Object.create(graph.nodes);
  const adjacency = Object.create(graph.adjacency);
  nodes.__nav_start__ = { id: "__nav_start__" };
  adjacency.__nav_start__ = [];
  adjacency.__nav_start__.push({ to: "A", km: 0, speed: 80 });
  const overlay = Object.create(graph);
  overlay.nodes = nodes;
  overlay.adjacency = adjacency;
  return overlay;
}

const overlay = routeFromSnaps(graph, [], []);
assert.strictEqual(Object.getPrototypeOf(overlay), graph);
assert.strictEqual(Object.getPrototypeOf(overlay.nodes), graph.nodes);
assert.strictEqual(Object.getPrototypeOf(overlay.adjacency), graph.adjacency);
assert.strictEqual(overlay.nodes.A, graph.nodes.A);
assert.strictEqual(overlay.adjacency.A, graph.adjacency.A);
assert(Object.hasOwn(overlay.nodes, "__nav_start__"));
assert(Object.hasOwn(overlay.adjacency, "__nav_start__"));
assert.equal(Object.keys(overlay.nodes).length, 1);
assert.equal(Object.keys(overlay.adjacency).length, 1);
assert.strictEqual(overlay.maxSpeedKmh, graph.maxSpeedKmh);
assert.strictEqual(overlay.heuristicScale, graph.heuristicScale);
const inheritedHeuristic = overlay.prepareGraph(overlay);
assert.equal(inheritedHeuristic, graph.heuristicScale);
assert.equal(prepareGraphCalls.length, 1);
assert.strictEqual(prepareGraphCalls[0], overlay);
assert(!Object.hasOwn(overlay, "maxSpeedKmh"), "heuristic boundary remains inherited from base graph");
assert(!Object.hasOwn(overlay, "heuristicScale"));
console.log("PASS: virtual route endpoints use prototype overlays; prepareGraph and heuristic boundaries are inherited");
