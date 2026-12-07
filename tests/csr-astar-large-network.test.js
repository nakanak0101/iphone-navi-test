const assert = require("node:assert/strict");
const { performance } = require("node:perf_hooks");
const CSR = require("../experiments/csr-graph.js");

let seed = 0x1badb002;
function random() {
  seed = (seed * 1664525 + 1013904223) >>> 0;
  return seed / 0x100000000;
}

const side = 180;
const nodes = Object.create(null);
const edges = [];
const id = (x,y) => x + ":" + y;
const toRad = Math.PI / 180;

function geoKm(a,b) {
  const lat1=a.lat*toRad,lat2=b.lat*toRad;
  const dLat=(b.lat-a.lat)*toRad,dLon=(b.lon-a.lon)*toRad;
  const q=Math.sin(dLat/2)**2+Math.cos(lat1)*Math.cos(lat2)*Math.sin(dLon/2)**2;
  return 6371.0088*2*Math.asin(Math.min(1,Math.sqrt(q)));
}

for(let y=0;y<side;y++) {
  for(let x=0;x<side;x++) {
    nodes[id(x,y)]={lon:139+x*0.0005,lat:35+y*0.0005};
  }
}
function addEdge(x1,y1,x2,y2,kind) {
  const from=id(x1,y1),to=id(x2,y2);
  const geo=geoKm(nodes[from],nodes[to]);
  const detour=kind==="express" ? 1.005+random()*0.03 : 1.0+random()*0.9;
  edges.push({
    from,to,
    km:geo*detour,
    speed:kind==="express" ? 80+random()*40 : 15+random()*85,
    way_id:kind+":"+((x1+y1)%13),
    toll:kind==="express" && random()<0.35
  });
}

for(let y=0;y<side;y++) {
  for(let x=0;x<side;x++) {
    if(x+1<side) {
      addEdge(x,y,x+1,y,"local");
      addEdge(x+1,y,x,y,"local");
    }
    if(y+1<side) {
      addEdge(x,y,x,y+1,"local");
      addEdge(x,y+1,x,y,"local");
    }
  }
}

// Add a sparse set of fast, mostly one-way long-distance corridors.
for(let i=0;i<side*2;i++) {
  const x1=Math.floor(random()*side);
  const y1=Math.floor(random()*side);
  const dx=Math.max(-70,Math.min(70,Math.floor((random()-0.5)*140)));
  const dy=Math.max(-70,Math.min(70,Math.floor((random()-0.5)*140)));
  const x2=Math.max(0,Math.min(side-1,x1+dx));
  const y2=Math.max(0,Math.min(side-1,y1+dy));
  if(x1!==x2||y1!==y2) addEdge(x1,y1,x2,y2,"express");
}

const graph=CSR.create({region:"csr-large-varied-network",nodes,edges,turnRestrictions:[]});
const start=id(0,0),goal=id(side-1,side-1);
const boundsStart=performance.now();
CSR.prepareTypedHeuristicBounds(graph);
const heuristicBoundsBuildMs=Number((performance.now()-boundsStart).toFixed(2));
assert(CSR.testTypedHeuristicConsistency(graph,goal,"fastest"));
assert(CSR.testTypedHeuristicConsistency(graph,goal,"shortest"));

function median(values) {
  const sorted=[...values].sort((a,b)=>a-b);
  return sorted[(sorted.length-1)>>1];
}
function compare(options) {
  let reference=null,astar=null;
  const dijkstraTimes=[],astarTimes=[];
  for(let i=0;i<5;i++) {
    let t0=performance.now();
    reference=CSR.findPathTypedDijkstra(graph,start,goal,"fastest",options);
    let t1=performance.now();
    astar=CSR.findPathTypedAStar(graph,start,goal,"fastest",options);
    let t2=performance.now();
    assert(reference && astar,"both methods must find a path for options "+JSON.stringify(options));
    assert(Math.abs(reference.cost-astar.cost)<1e-7,
      "A* must preserve the typed Dijkstra optimal cost");
    dijkstraTimes.push(t1-t0);
    astarTimes.push(t2-t1);
  }
  return {
    options,
    dijkstraVisited:reference.visited,
    astarVisited:astar.visited,
    expansionReductionPercent:Number(((1-astar.visited/reference.visited)*100).toFixed(2)),
    dijkstraMedianMs:Number(median(dijkstraTimes).toFixed(2)),
    astarMedianMs:Number(median(astarTimes).toFixed(2)),
    typedWorkspaceBytes:reference.searchWorkspaceBytes,
    astarWorkspaceBytes:astar.searchWorkspaceBytes,
    samples:dijkstraTimes.length
  };
}

console.log(JSON.stringify({
  nodes:graph.nodeCount,
  directedEdges:graph.edgeCount,
  heuristicBoundsBuildMs,
  aStarHeuristicCacheBytes:graph.nodeCount*4,
  estimatedChibaAStarHeuristicCacheBytes:1941701*4,
  fastest:compare({avoidTolls:false}),
  fastestAvoidTolls:compare({avoidTolls:true})
},null,2));
console.log("PASS: admissible A* and typed Dijkstra return identical optimal costs on larger varied directed network; edge-wise heuristic consistency verified");
