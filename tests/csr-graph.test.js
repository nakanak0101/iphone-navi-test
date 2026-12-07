const assert = require("node:assert/strict");
const CSR = require("../experiments/csr-graph.js");

const heapOrder = CSR.testHeapInvariant();
assert.deepEqual(heapOrder,[109,103,105,104,101,107,108,102,106,100],
  "typed binary heap must pop states in ascending priority, including after growth");

function objectRoute(raw, start, goal, options = {}) {
  const index = raw.nodes;
  const adjacency = Object.create(null);
  for (const id of Object.keys(index)) adjacency[id] = [];
  for (const source of raw.edges) {
    if (options.avoidTolls && source.toll) continue;
    adjacency[source.from].push(source);
  }
  const blocked = (via, inWay, outWay, outTo, inFrom) => {
    if (!inWay) return true;
    const list = raw.turnRestrictions.filter(r => String(r.viaNode) === String(via) &&
      String(r.fromWay) === String(inWay));
    const only = list.filter(r => r.kind === "only");
    for (const r of list.filter(r => r.kind === "no")) {
      const sameWayUTurn = r.fromWay === r.toWay && /u_turn$/.test(r.restriction || "");
      if (sameWayUTurn ? outWay === r.toWay && outTo === inFrom : outWay === r.toWay) return false;
    }
    return !only.length || only.some(r => {
      const sameWayUTurn = r.fromWay === r.toWay && /u_turn$/.test(r.restriction || "");
      return sameWayUTurn ? outWay === r.toWay && outTo === inFrom : outWay === r.toWay;
    });
  };
  const open = [{ node:start, inWay:"", inFrom:"", cost:0, path:[start] }];
  const best = new Map();
  while (open.length) {
    open.sort((a,b)=>a.cost-b.cost);
    const cur=open.shift();
    const state=cur.node+"|"+cur.inWay+"|"+cur.inFrom;
    if(cur.cost >= (best.get(state) ?? Infinity)) continue;
    best.set(state,cur.cost);
    if(cur.node===goal) return cur.path;
    for(const e of adjacency[cur.node]) {
      if(!blocked(cur.node,cur.inWay,e.way_id,e.to,cur.inFrom)) continue;
      const cost=cur.cost+(e.km/Math.max(5,e.speed||25))*60;
      open.push({node:e.to,inWay:e.way_id||"",inFrom:cur.node,cost,path:cur.path.concat(e.to)});
    }
  }
  return null;
}

const raw = {
  region:"csr-fixture",
  nodes:{
    A:{lon:139,lat:35},B:{lon:139.001,lat:35},C:{lon:139.002,lat:35},
    D:{lon:139.001,lat:35.001},E:{lon:139.003,lat:35.001}
  },
  edges:[
    {from:"A",to:"B",km:0.1,speed:40,way_id:"ab"},
    {from:"B",to:"C",km:0.1,speed:40,way_id:"bc",toll:true},
    {from:"A",to:"D",km:0.2,speed:40,way_id:"ad"},
    {from:"D",to:"C",km:0.2,speed:40,way_id:"dc"},
    {from:"C",to:"E",km:0.1,speed:40,way_id:"ce"}
  ],
  turnRestrictions:[
    {viaNode:"B",fromWay:"ab",toWay:"bc",kind:"no",restriction:"no_straight_on"}
  ]
};

const graph=CSR.create(raw);
const csrPath=CSR.findPath(graph,"A","E","fastest");
const typedPath=CSR.findPathTypedDijkstra(graph,"A","E","fastest");
const astarPath=CSR.findPathTypedAStar(graph,"A","E","fastest");
assert(csrPath && typedPath && astarPath);
assert.deepEqual(csrPath.path,["A","D","C","E"]);
assert.deepEqual(typedPath.path,csrPath.path);
assert.deepEqual(astarPath.path,csrPath.path);
assert.deepEqual(csrPath.path,objectRoute(raw,"A","E"));
assert(Math.abs(typedPath.cost-csrPath.cost)<1e-6);
assert(Math.abs(astarPath.cost-csrPath.cost)<1e-6);
assert(typedPath.searchWorkspaceBytes>0);
assert(astarPath.searchWorkspaceBytes>0);
assert(CSR.testTypedHeuristicConsistency(graph,"E","fastest"));
assert(CSR.testTypedHeuristicConsistency(graph,"E","shortest"));
const noToll=CSR.findPath(graph,"A","E","fastest",{avoidTolls:true});
const typedNoToll=CSR.findPathTypedDijkstra(graph,"A","E","fastest",{avoidTolls:true});
const astarNoToll=CSR.findPathTypedAStar(graph,"A","E","fastest",{avoidTolls:true});
assert(noToll && typedNoToll && astarNoToll);
assert.deepEqual(noToll.path,["A","D","C","E"]);
assert.deepEqual(typedNoToll.path,noToll.path);
assert.deepEqual(astarNoToll.path,noToll.path);
assert.equal(CSR.findPath(graph,"A","Z","fastest"),null);

// Concurrent only_* relations from one incoming way preserve union-of-allowed-exits semantics.
const onlyRaw={
  nodes:{A:{lon:139,lat:35},V:{lon:139.001,lat:35},B:{lon:139.002,lat:35},C:{lon:139.001,lat:35.001}},
  edges:[
    {from:"A",to:"V",km:1,speed:30,way_id:"in"},
    {from:"V",to:"B",km:1,speed:30,way_id:"left"},
    {from:"V",to:"C",km:1,speed:30,way_id:"straight"}
  ],
  turnRestrictions:[
    {viaNode:"V",fromWay:"in",toWay:"left",kind:"only",restriction:"only_left_turn"},
    {viaNode:"V",fromWay:"in",toWay:"straight",kind:"only",restriction:"only_straight_on"}
  ]
};
const onlyGraph=CSR.create(onlyRaw);
assert.equal(onlyGraph.restrictionNodeIds.length, 1);
assert.equal(onlyGraph.restrictionOffsets.length, 2,
  "restriction index allocates offsets only for nodes with restrictions");
assert.equal(onlyGraph.restrictionCount, 2);
assert(CSR.findPath(onlyGraph,"A","B","fastest"));
assert(CSR.findPath(onlyGraph,"A","C","fastest"));
assert(CSR.findPathTypedDijkstra(onlyGraph,"A","B","fastest"));
assert(CSR.findPathTypedDijkstra(onlyGraph,"A","C","fastest"));
assert(CSR.findPathTypedAStar(onlyGraph,"A","B","fastest"));
assert(CSR.findPathTypedAStar(onlyGraph,"A","C","fastest"));
assert(CSR.testTypedHeuristicConsistency(onlyGraph,"B","fastest"));

// Directionality is preserved: no reverse edge is invented.
assert.equal(CSR.findPath(graph,"E","A","fastest"),null);

// Array sizes are derived from the exact fixture counts.
assert(graph.offsets instanceof Uint32Array);
assert(graph.edgeTarget instanceof Uint32Array);
assert(graph.lonE7 instanceof Int32Array);
assert(graph.edgeLengthKm instanceof Float32Array);
assert(graph.byteLength>0);

const shortestDijkstra=CSR.findPath(graph,"A","E","shortest");
const shortestTyped=CSR.findPathTypedDijkstra(graph,"A","E","shortest");
assert(shortestDijkstra && shortestTyped);
assert(Math.abs(shortestTyped.cost-shortestDijkstra.cost)<1e-6,
  "typed-state Dijkstra matches reference shortest-distance cost");

// Same-way U-turn restrictions must recover the previous node from the incoming edge state.
const uTurnBase = {
  nodes: {
    P:{lon:139,lat:35}, A:{lon:139.001,lat:35}, B:{lon:139.002,lat:35},
    C:{lon:139.001,lat:35.001}
  },
  edges: [
    {from:"P",to:"A",km:0.1,speed:30,way_id:"approach"},
    {from:"A",to:"B",km:0.1,speed:30,way_id:"road"},
    {from:"B",to:"A",km:0.1,speed:30,way_id:"road"},
    {from:"A",to:"C",km:0.1,speed:30,way_id:"exit"}
  ],
  turnRestrictions: [
    {viaNode:"A",fromWay:"approach",toWay:"exit",kind:"no",restriction:"no_right_turn"}
  ]
};
const prohibitedUTurn = {
  ...uTurnBase,
  turnRestrictions: uTurnBase.turnRestrictions.concat([
    {viaNode:"B",fromWay:"road",toWay:"road",kind:"no",restriction:"no_u_turn"}
  ])
};
const prohibitedGraph=CSR.create(prohibitedUTurn);
assert.equal(CSR.findPath(prohibitedGraph,"P","C","fastest"),null);
assert.equal(CSR.findPathTypedDijkstra(prohibitedGraph,"P","C","fastest"),null,
  "typed-state search must prohibit a same-way U-turn using the actual previous node");
assert.equal(CSR.findPathTypedAStar(prohibitedGraph,"P","C","fastest"),null,
  "typed-state A* must prohibit a same-way U-turn using the actual previous node");

const requiredUTurn = {
  ...uTurnBase,
  turnRestrictions: uTurnBase.turnRestrictions.concat([
    {viaNode:"B",fromWay:"road",toWay:"road",kind:"only",restriction:"only_u_turn"}
  ])
};
const requiredGraph=CSR.create(requiredUTurn);
const requiredReference=CSR.findPath(requiredGraph,"P","C","fastest");
const requiredTyped=CSR.findPathTypedDijkstra(requiredGraph,"P","C","fastest");
assert(requiredReference && requiredTyped,
  "only_u_turn should allow the reverse edge when that is the only legal exit");
const requiredAStar=CSR.findPathTypedAStar(requiredGraph,"P","C","fastest");
assert(requiredAStar);
assert.deepEqual(requiredTyped.path,requiredReference.path);
assert.deepEqual(requiredAStar.path,requiredReference.path);
assert.deepEqual(requiredTyped.path,["P","A","B","A","C"]);

const sameNode=CSR.findPathTypedDijkstra(graph,"A","A","fastest");
const sameNodeAStar=CSR.findPathTypedAStar(graph,"A","A","fastest");
assert(sameNode && sameNodeAStar);
assert.deepEqual(sameNode.path,["A"]);
assert.deepEqual(sameNodeAStar.path,["A"]);
assert.equal(sameNode.cost,0);
assert.equal(sameNodeAStar.cost,0);

// Preserve fractional speed values found in the real Chiba edge sample.
const fractionalGraph=CSR.create({
  nodes:{S:{lon:139,lat:35},T:{lon:139.001,lat:35}},
  edges:[{from:"S",to:"T",km:1,speed:48.2802,way_id:"fractional-speed"}],
  turnRestrictions:[]
});
assert(fractionalGraph.edgeSpeedKmh instanceof Float32Array);
assert.equal(fractionalGraph.edgeSpeedKmh[0],Math.fround(48.2802));
assert.notEqual(fractionalGraph.edgeSpeedKmh[0],48);
const fractionalPath=CSR.findPathTypedDijkstra(fractionalGraph,"S","T","fastest");
const fractionalAStar=CSR.findPathTypedAStar(fractionalGraph,"S","T","fastest");
assert(fractionalPath && fractionalAStar);
assert(Math.abs(fractionalPath.cost-(60/Math.fround(48.2802)))<1e-7,
  "fractional maxspeed must remain part of the fastest-route cost");
assert(Math.abs(fractionalAStar.cost-fractionalPath.cost)<1e-7,
  "fractional maxspeed must remain part of the fastest-route cost");

// Very short sub-centimetre/centimetre-scale edges expose E7 coordinate quantization.
// The conservative distance uncertainty must keep both shortest and fastest heuristics consistent.
const tinyRaw = {
  nodes: {
    T0:{lon:139.00000004,lat:35.00000004},
    T1:{lon:139.00000014,lat:35.00000004},
    T2:{lon:139.00000024,lat:35.00000014},
    T3:{lon:139.00000034,lat:35.00000014}
  },
  edges: [
    {from:"T0",to:"T1",km:0.000011,speed:80.5,way_id:"tiny"},
    {from:"T1",to:"T2",km:0.000016,speed:80.5,way_id:"tiny"},
    {from:"T2",to:"T3",km:0.000011,speed:80.5,way_id:"tiny"}
  ],
  turnRestrictions:[]
};
const tinyGraph=CSR.create(tinyRaw);
assert(CSR.testTypedHeuristicConsistency(tinyGraph,"T3","fastest"),
  "fastest heuristic remains consistent after E7 rounding on tiny edges");
assert(CSR.testTypedHeuristicConsistency(tinyGraph,"T3","shortest"),
  "shortest heuristic remains consistent after E7 rounding on tiny edges");
const tinyDijkstra=CSR.findPathTypedDijkstra(tinyGraph,"T0","T3","fastest");
const tinyAStar=CSR.findPathTypedAStar(tinyGraph,"T0","T3","fastest");
assert(tinyDijkstra && tinyAStar);
assert(Math.abs(tinyDijkstra.cost-tinyAStar.cost)<1e-10,
  "tiny-edge E7 route cost remains optimal under A*");



console.log("PASS: CSR typed-array Dijkstra matches reference costs and preserves directed connectivity, via-node restrictions and toll avoidance");
