#!/usr/bin/env node
"use strict";

// Differential contract: the production V1.6.1 JSON router remains the
// reference. This test compares routing costs/reachability against the
// experimental NAVICSR1 typed-state A* without activating it in the PWA.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const CSR = require("../js/csr-runtime.js");

const appDir = process.argv[2];
if (!appDir) throw new Error("Usage: node tests/csr-json-router-equivalence.test.js <extracted-v1.6.1-app-dir>");
global.window = global;
for (const file of ["js/osm-graph.js", "js/router.js"]) {
  const fullPath = path.join(appDir, file);
  if (!fs.existsSync(fullPath)) throw new Error("Missing production reference file: " + fullPath);
  vm.runInThisContext(fs.readFileSync(fullPath, "utf8"), { filename: fullPath });
}
const OSM = global.NaviOSMGraph;
const Router = global.NaviRouter;
assert(OSM && Router, "production JSON router and graph converter must load");

let seed = 0x7a4d2c19;
function random() {
  seed = (seed * 1664525 + 1013904223) >>> 0;
  return seed / 0x100000000;
}
function pick(items) { return items[Math.floor(random() * items.length)]; }

function makeGraph(caseNo) {
  const count = 12 + Math.floor(random() * 13);
  const nodes = Object.create(null);
  for (let i = 0; i < count; i++) {
    nodes["n" + i] = {
      lon: 139 + i * 0.00035 + random() * 0.00002,
      lat: 35 + (i % 5) * 0.00031 + random() * 0.00002
    };
  }
  const edges = [];
  const seen = new Set();
  const add = (from, to, way, extra = {}) => {
    const key = from + ">" + to + "@" + way;
    if (seen.has(key)) return;
    seen.add(key);
    edges.push({
      from: "n" + from, to: "n" + to,
      km: 0.025 + random() * 0.9,
      // Include speeds below 5 km/h to test the router's effective 5 km/h floor.
      speed: random() < 0.15 ? 1 + random() * 3.5 : 5 + random() * 95,
      highway: "residential", name: "road-" + way, way_id: String(way),
      oneway: false, bridge: "no", tunnel: "no", layer: "0",
      toll: random() < 0.16, ...extra
    });
  };

  // Connected bidirectional spine and additional directed parallel shortcuts.
  for (let i = 0; i < count - 1; i++) {
    const way = "w" + (i % 7);
    add(i, i + 1, way);
    add(i + 1, i, way);
  }
  for (let i = 0; i < count * 3; i++) {
    const from = Math.floor(random() * count);
    const to = Math.floor(random() * count);
    if (from !== to) add(from, to, "w" + Math.floor(random() * 11));
  }

  const restrictions = [];
  for (let via = 1; via < count - 1; via++) {
    const incoming = edges.filter(edge => edge.to === "n" + via);
    const outgoing = edges.filter(edge => edge.from === "n" + via);
    if (!incoming.length || !outgoing.length || random() > 0.55) continue;
    const fromWay = pick(incoming).way_id;
    const toWay = pick(outgoing).way_id;
    const kind = random() < 0.55 ? "no" : "only";
    restrictions.push({
      viaNode: "n" + via, fromWay, toWay, kind,
      restriction: kind + "_straight_on"
    });
  }
  return {
    schemaVersion: 3, region: "diff-" + caseNo,
    nodes, edges, turnRestrictions: restrictions
  };
}

let comparisons = 0;
let reachable = 0;
let noRoute = 0;
let maxAbsoluteError = 0;
let maxRelativeError = 0;

function compare(raw, start, goal, mode, options) {
  const jsonGraph = OSM.toGraph(raw);
  Router.prepareGraph(jsonGraph);
  const jsonResult = Router.findPath(jsonGraph, start, goal, mode, options);
  const csrGraph = CSR.create(raw);
  const csrResult = CSR.findPathTypedAStar(csrGraph, start, goal, mode, options);

  assert.equal(csrResult === null, jsonResult === null,
    "reachability mismatch: " + JSON.stringify({ region: raw.region, start, goal, mode, options }));
  if (!jsonResult) {
    noRoute++;
  } else {
    reachable++;
    const absolute = Math.abs(csrResult.cost - jsonResult.cost);
    const relative = absolute / Math.max(1e-9, Math.abs(jsonResult.cost));
    maxAbsoluteError = Math.max(maxAbsoluteError, absolute);
    maxRelativeError = Math.max(maxRelativeError, relative);
    assert(
      absolute <= 1e-7 + 2e-5 * Math.abs(jsonResult.cost),
      "route cost mismatch: " + JSON.stringify({
        region: raw.region, start, goal, mode, options,
        jsonCost: jsonResult.cost, csrCost: csrResult.cost,
        absoluteError: absolute, relativeError: relative
      })
    );
  }
  comparisons++;
}

for (let graphNo = 0; graphNo < 24; graphNo++) {
  const raw = makeGraph(graphNo);
  const ids = Object.keys(raw.nodes);
  for (let query = 0; query < 12; query++) {
    const start = pick(ids);
    const goal = pick(ids);
    for (const mode of ["fastest", "shortest"]) {
      for (const avoidTolls of [false, true]) {
        compare(raw, start, goal, mode, { avoidTolls });
      }
    }
  }
}

// Explicit compatibility fixture: the live V1.6.1 router combines multiple
// only_* relations for one approach as the union of allowed exits. CSR must
// preserve that exact behavior until a separately versioned semantic change.
const onlyUnion = {
  schemaVersion: 3, region: "only-union",
  nodes: {
    a: { lon: 139.0000, lat: 35.0000 },
    v: { lon: 139.0010, lat: 35.0000 },
    b: { lon: 139.0020, lat: 35.0000 },
    c: { lon: 139.0010, lat: 35.0010 }
  },
  edges: [
    { from: "a", to: "v", km: 0.1, speed: 30, way_id: "from", highway: "residential", name: "approach" },
    { from: "v", to: "b", km: 0.1, speed: 30, way_id: "exit-b", highway: "residential", name: "exit B" },
    { from: "v", to: "c", km: 0.12, speed: 25, way_id: "exit-c", highway: "residential", name: "exit C" }
  ],
  turnRestrictions: [
    { viaNode: "v", fromWay: "from", toWay: "exit-b", kind: "only", restriction: "only_straight_on" },
    { viaNode: "v", fromWay: "from", toWay: "exit-c", kind: "only", restriction: "only_right_turn" }
  ]
};
compare(onlyUnion, "a", "b", "shortest", {});
compare(onlyUnion, "a", "c", "shortest", {});
const oldGraph = OSM.toGraph(onlyUnion);
assert(Router.findPath(oldGraph, "a", "b", "shortest", {}));
assert(Router.findPath(oldGraph, "a", "c", "shortest", {}));

// Graph-derived route-state indexes are immutable and must be reused rather
// than rebuilding a full edge-to-state map on every route request.
const cachedGraph = CSR.create(onlyUnion);
const firstCachedRoute = CSR.findPathTypedAStar(cachedGraph, "a", "b", "shortest", {});
assert(firstCachedRoute);
const cachedIndex = cachedGraph._searchStateIndex;
assert(cachedIndex, "first route should build the graph-derived search index");
const secondCachedRoute = CSR.findPathTypedAStar(cachedGraph, "a", "c", "shortest", {});
assert(secondCachedRoute);
assert.equal(cachedGraph._searchStateIndex, cachedIndex,
  "subsequent route calculations must reuse the same search-state index");
assert(firstCachedRoute.searchIndexBytes > 0);
assert(secondCachedRoute.searchIndexBytes > 0);


console.log(JSON.stringify({
  result: "PASS",
  reference: "V1.6.1 JSON router",
  experimental: "NAVICSR1 typed-state A*",
  comparisons,
  reachable,
  noRoute,
  maxAbsoluteCostError: maxAbsoluteError,
  maxRelativeCostError: maxRelativeError,
  onlyRestrictionPolicy: "legacy union parity",
  lowSpeedFloorIncluded: true,
  note: "Synthetic randomized differential tests only; not full Chiba PBF or iPhone Safari validation."
}, null, 2));
