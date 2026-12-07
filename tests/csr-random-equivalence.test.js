const assert = require("node:assert/strict");
const CSR = require("../experiments/csr-graph.js");

let seed = 0x6d2b79f5;
function random() {
  seed = (seed * 1664525 + 1013904223) >>> 0;
  return seed / 0x100000000;
}
function int(max) { return Math.floor(random() * max); }

function makeGraph(caseNo) {
  const count = 12 + int(9);
  const nodes = Object.create(null);
  for (let i = 0; i < count; i++) {
    nodes["n" + i] = {
      lon: 139 + i * 0.0003 + random() * 0.00001,
      lat: 35 + (i % 4) * 0.0003 + random() * 0.00001
    };
  }
  const edges = [];
  const seen = new Set();
  const add = (from, to, way) => {
    const key = from + ">" + to + "@" + way;
    if (seen.has(key)) return;
    seen.add(key);
    edges.push({
      from: "n" + from,
      to: "n" + to,
      km: 0.03 + random() * 0.8,
      speed: 20 + random() * 90,
      way_id: way,
      toll: random() < 0.12
    });
  };

  // A connected bidirectional backbone plus varied one-way shortcuts.
  for (let i = 0; i < count - 1; i++) {
    const way = "w" + (i % 5);
    add(i, i + 1, way);
    add(i + 1, i, way);
  }
  for (let i = 0; i < count * 2; i++) {
    const from = int(count), to = int(count);
    if (from !== to) add(from, to, "w" + int(7));
  }

  const restrictions = [];
  for (let via = 1; via < count - 1; via++) {
    const incoming = edges.filter(e => e.to === "n" + via);
    const outgoing = edges.filter(e => e.from === "n" + via);
    if (!incoming.length || !outgoing.length || random() > 0.32) continue;
    const from = incoming[int(incoming.length)].way_id;
    const to = outgoing[int(outgoing.length)].way_id;
    restrictions.push({
      viaNode: "n" + via,
      fromWay: from,
      toWay: to,
      kind: random() < 0.5 ? "no" : "only",
      restriction: "no_straight_on"
    });
    if (random() < 0.1) {
      const second = outgoing[int(outgoing.length)].way_id;
      if (second !== to) restrictions.push({
        viaNode: "n" + via,
        fromWay: from,
        toWay: second,
        kind: "only",
        restriction: "only_straight_on"
      });
    }
  }
  return { region: "random-" + caseNo, nodes, edges, turnRestrictions: restrictions };
}

function compare(raw, start, goal, mode, options) {
  const graph = CSR.create(raw);
  const objectResult = CSR.findPath(graph, start, goal, mode, options);
  const typedResult = CSR.findPathTypedDijkstra(graph, start, goal, mode, options);
  assert.equal(typedResult === null, objectResult === null,
    "both implementations must agree on reachability");
  if (objectResult) {
    assert(Math.abs(typedResult.cost - objectResult.cost) <= 1e-7,
      "route cost mismatch " + JSON.stringify({
        region: raw.region, start, goal, mode, options,
        objectCost: objectResult.cost, typedCost: typedResult.cost
      }));
    assert(typedResult.path[0] === start && typedResult.path.at(-1) === goal,
      "typed path endpoints must match query");
  }
}

let comparisons = 0;
for (let c = 0; c < 20; c++) {
  const raw = makeGraph(c);
  const ids = Object.keys(raw.nodes);
  const graph = CSR.create(raw);
  for (let q = 0; q < 12; q++) {
    const start = ids[int(ids.length)];
    const goal = ids[int(ids.length)];
    for (const mode of ["fastest", "shortest"]) {
      for (const avoidTolls of [false, true]) {
        const options = { avoidTolls };
        const expected = CSR.findPath(graph, start, goal, mode, options);
        const actual = CSR.findPathTypedDijkstra(graph, start, goal, mode, options);
        const astar = CSR.findPathTypedAStar(graph, start, goal, mode, options);
        assert.equal(actual === null, expected === null,
          "typed Dijkstra reachability differs in " + raw.region);
        assert.equal(astar === null, expected === null,
          "typed A* reachability differs in " + raw.region);
        if (expected) {
          assert(Math.abs(actual.cost - expected.cost) <= 1e-7,
            "Dijkstra cost differs in " + raw.region + " " + mode + " avoidTolls=" + avoidTolls);
          assert(Math.abs(astar.cost - expected.cost) <= 1e-7,
            "A* cost differs in " + raw.region + " " + mode + " avoidTolls=" + avoidTolls);
          assert.equal(actual.path[0], start);
          assert.equal(actual.path.at(-1), goal);
          assert.equal(astar.path[0], start);
          assert.equal(astar.path.at(-1), goal);
        }
        assert(CSR.testTypedHeuristicConsistency(graph, goal, mode),
          "A* heuristic must be consistent on every directed edge in " + raw.region);
        comparisons++;
      }
    }
  }
}
console.log("PASS: typed-state Dijkstra and admissible A* match Map/Set Dijkstra on " + comparisons +
  " deterministic random route queries across 20 directed graphs; heuristic consistency verified");
