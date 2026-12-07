const assert = require("node:assert/strict");
const { performance } = require("node:perf_hooks");
const CSR = require("../experiments/csr-graph.js");

const side = 45;
const nodes = Object.create(null);
const edges = [];
const id = (x,y) => x + ":" + y;
const toRad = Math.PI / 180;
function distance(a,b) {
  const lat1=a.lat*toRad,lat2=b.lat*toRad;
  const dLat=(b.lat-a.lat)*toRad,dLon=(b.lon-a.lon)*toRad;
  const q=Math.sin(dLat/2)**2+Math.cos(lat1)*Math.cos(lat2)*Math.sin(dLon/2)**2;
  return 6371.0088*2*Math.asin(Math.min(1,Math.sqrt(q)));
}
for(let y=0;y<side;y++) {
  for(let x=0;x<side;x++) {
    nodes[id(x,y)]={lon:139+x*0.001,lat:35+y*0.001};
  }
}
function addEdge(x1,y1,x2,y2) {
  const from=id(x1,y1),to=id(x2,y2);
  edges.push({from,to,km:distance(nodes[from],nodes[to]),speed:40,way_id:"grid"});
}
for(let y=0;y<side;y++) {
  for(let x=0;x<side;x++) {
    if(x+1<side){addEdge(x,y,x+1,y);addEdge(x+1,y,x,y);}
    if(y+1<side){addEdge(x,y,x,y+1);addEdge(x,y+1,x,y);}
  }
}
const graph=CSR.create({region:"csr-grid-benchmark",nodes,edges,turnRestrictions:[]});
const start=id(0,0),goal=id(side-1,side-1);

function assertEquivalent(startNode,goalNode,mode) {
  const reference=CSR.findPath(graph,startNode,goalNode,mode);
  const compact=CSR.findPathTypedDijkstra(graph,startNode,goalNode,mode);
  assert(reference && compact,"both searches find a path for "+startNode+" -> "+goalNode);
  assert(Math.abs(reference.cost-compact.cost)<1e-7,
    "typed-state Dijkstra must match the reference optimum for "+startNode+" -> "+goalNode+" ("+mode+")");
  return {reference,compact};
}

// Warm up both implementations before collecting timing samples.
for(let i=0;i<3;i++) assertEquivalent(start,goal,"fastest");

let referenceResult=null,typedResult=null;
const referenceTimes=[],typedTimes=[];
for(let i=0;i<11;i++) {
  let t0=performance.now();
  referenceResult=CSR.findPath(graph,start,goal,"fastest");
  let t1=performance.now();
  typedResult=CSR.findPathTypedDijkstra(graph,start,goal,"fastest");
  let t2=performance.now();
  assert(referenceResult && typedResult);
  assert(Math.abs(referenceResult.cost-typedResult.cost)<1e-7);
  referenceTimes.push(t1-t0);
  typedTimes.push(t2-t1);
}

// Check additional deterministic origin/destination pairs in both cost modes.
const pairs=[
  [[0,0],[44,44]], [[44,0],[0,44]], [[22,0],[22,44]],
  [[0,22],[44,22]], [[7,13],[39,31]], [[41,8],[3,36]],
  [[12,40],[33,4]], [[44,44],[0,0]], [[18,27],[42,2]],
  [[2,43],[37,11]], [[31,17],[5,39]]
];
let pairChecks=0;
for(const [[sx,sy],[gx,gy]] of pairs) {
  for(const mode of ["fastest","shortest"]) {
    assertEquivalent(id(sx,sy),id(gx,gy),mode);
    pairChecks++;
  }
}

function median(values) {
  const sorted=[...values].sort((a,b)=>a-b);
  return sorted[(sorted.length-1)>>1];
}

assert.equal(referenceResult.visited,typedResult.visited,
  "zero-heuristic typed-state Dijkstra should expand the same grid states");
assert(typedResult.searchWorkspaceBytes>0);
console.log(JSON.stringify({
  nodes:graph.nodeCount,
  directedEdges:graph.edgeCount,
  differentialPairs:pairChecks,
  referenceVisited:referenceResult.visited,
  typedVisited:typedResult.visited,
  visitedDelta:typedResult.visited-referenceResult.visited,
  referenceMedianMs:Number(median(referenceTimes).toFixed(3)),
  typedMedianMs:Number(median(typedTimes).toFixed(3)),
  typedWorkspaceBytes:typedResult.searchWorkspaceBytes,
  timingSamples:referenceTimes.length
},null,2));
console.log("PASS: typed-state Dijkstra matches corrected reference costs across deterministic grid pairs and both cost modes");
