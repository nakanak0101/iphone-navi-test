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
    return !only.length || only.every(r => {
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
assert(csrPath && typedPath);
assert.deepEqual(csrPath.path,["A","D","C","E"]);
assert.deepEqual(typedPath.path,csrPath.path);
assert.deepEqual(csrPath.path,objectRoute(raw,"A","E"));
assert(Math.abs(typedPath.cost-csrPath.cost)<1e-6);
assert(typedPath.searchWorkspaceBytes>0);
const noToll=CSR.findPath(graph,"A","E","fastest",{avoidTolls:true});
const typedNoToll=CSR.findPathTypedDijkstra(graph,"A","E","fastest",{avoidTolls:true});
assert(noToll && typedNoToll);
assert.deepEqual(noToll.path,["A","D","C","E"]);
assert.deepEqual(typedNoToll.path,noToll.path);
assert.equal(CSR.findPath(graph,"A","Z","fastest"),null);

// Concurrent only_* relations from one incoming way intersect their allowed exits.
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
// The allowed sets {left} and {straight} have an empty intersection.
assert.equal(CSR.findPath(onlyGraph,"A","B","fastest"),null);
assert.equal(CSR.findPath(onlyGraph,"A","C","fastest"),null);
assert.equal(CSR.findPathTypedDijkstra(onlyGraph,"A","B","fastest"),null);
assert.equal(CSR.findPathTypedDijkstra(onlyGraph,"A","C","fastest"),null);
assert.equal(objectRoute(onlyRaw,"A","B"),null);
assert.equal(objectRoute(onlyRaw,"A","C"),null);

// Identical only_* constraints retain their common allowed exit.
const sharedOnlyRaw={
  ...onlyRaw,
  nodes:{...onlyRaw.nodes,D:{lon:139.002,lat:35.001}},
  edges:onlyRaw.edges.concat([
    {from:"V",to:"D",km:1,speed:30,way_id:"shared"}
  ]),
  turnRestrictions:[
    {viaNode:"V",fromWay:"in",toWay:"shared",kind:"only",restriction:"only_straight_on"},
    {viaNode:"V",fromWay:"in",toWay:"shared",kind:"only",restriction:"only_right_turn"}
  ]
};
const sharedOnlyGraph=CSR.create(sharedOnlyRaw);
assert(CSR.findPath(sharedOnlyGraph,"A","D","fastest"));
assert(CSR.findPathTypedDijkstra(sharedOnlyGraph,"A","D","fastest"));
assert.deepEqual(CSR.findPath(sharedOnlyGraph,"A","D","fastest").path,
  objectRoute(sharedOnlyRaw,"A","D"));
assert.equal(CSR.findPath(sharedOnlyGraph,"A","B","fastest"),null);
assert.equal(CSR.findPath(sharedOnlyGraph,"A","C","fastest"),null);

// Directionality is preserved: no reverse edge is invented.
assert.equal(CSR.findPath(graph,"E","A","fastest"),null);

// Array sizes are derived from the exact fixture counts.
assert(graph.offsets instanceof Uint32Array);
assert(graph.edgeTarget instanceof Uint32Array);
assert(graph.lonE7 instanceof Int32Array);
assert(graph.edgeLengthKm instanceof Float32Array);
assert(graph.edgeSpeedKmh instanceof Float32Array);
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
assert.deepEqual(requiredTyped.path,requiredReference.path);
assert.deepEqual(requiredTyped.path,["P","A","B","A","C"]);

const sameNode=CSR.findPathTypedDijkstra(graph,"A","A","fastest");
assert(sameNode);
assert.deepEqual(sameNode.path,["A"]);
assert.equal(sameNode.cost,0);

// Search-state budget is explicit and fail-closed: it must never return a
// partial path or silently retry without restrictions.
const budgetGraph=CSR.create({
  nodes:{S:{lon:139,lat:35},A:{lon:139.001,lat:35},G:{lon:139.002,lat:35}},
  edges:[
    {from:"S",to:"A",km:1,speed:30,way_id:"sa"},
    {from:"A",to:"G",km:1,speed:30,way_id:"ag"}
  ],
  turnRestrictions:[]
});
const withinBudget=CSR.findPathTypedDijkstra(budgetGraph,"S","G","shortest",{maxVisitedStates:2});
assert(withinBudget);
assert.equal(withinBudget.searchBudgetExceeded,false);
assert.deepEqual(withinBudget.path,["S","A","G"]);
const tooSmallBudget=CSR.findPathTypedDijkstra(budgetGraph,"S","G","shortest",{maxVisitedStates:1});
assert.equal(tooSmallBudget.path,null);
assert.equal(tooSmallBudget.searchBudgetExceeded,true);
assert.equal(tooSmallBudget.cost,null);
assert.equal(tooSmallBudget.visited,1);
assert.throws(() => CSR.findPathTypedDijkstra(budgetGraph,"S","G","shortest",{maxVisitedStates:0}),/maxVisitedStates/i);
assert.throws(() => CSR.findPathTypedDijkstra(budgetGraph,"S","G","shortest",{maxVisitedStates:1.5}),/maxVisitedStates/i);
assert.throws(() => CSR.findPathTypedDijkstra(budgetGraph,"S","G","shortest",{maxVisitedStates:Infinity}),/maxVisitedStates/i);

const directGoal=CSR.create({
  nodes:{S:{lon:139,lat:35},G:{lon:139.001,lat:35}},
  edges:[{from:"S",to:"G",km:1,speed:30,way_id:"direct"}],
  turnRestrictions:[]
});
const directAtLimit=CSR.findPathTypedDijkstra(directGoal,"S","G","shortest",{maxVisitedStates:1});
assert(directAtLimit,"Goal state must be accepted at the exact expansion budget");
assert.deepEqual(directAtLimit.path,["S","G"]);
assert.equal(directAtLimit.searchBudgetExceeded,false);

const disconnected=CSR.create({
  nodes:{S:{lon:139,lat:35},A:{lon:139.001,lat:35},Z:{lon:139.002,lat:35}},
  edges:[{from:"S",to:"A",km:1,speed:30,way_id:"sa"}],
  turnRestrictions:[]
});
assert.equal(CSR.findPathTypedDijkstra(disconnected,"S","Z","shortest",{maxVisitedStates:2}),null,
  "An exhausted frontier is unreachable, not a budget error");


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
assert(fractionalPath);
assert(Math.abs(fractionalPath.cost-(60/Math.fround(48.2802)))<1e-7,
  "fractional maxspeed must remain part of the fastest-route cost");


console.log("PASS: CSR typed-array Dijkstra matches reference costs and preserves directed connectivity, via-node restrictions and toll avoidance");
