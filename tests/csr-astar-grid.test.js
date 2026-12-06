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

const t0=performance.now();
const dijkstra=CSR.findPath(graph,start,goal,"fastest");
const t1=performance.now();
const astar=CSR.findPathAStarTyped(graph,start,goal,"fastest");
const t2=performance.now();

assert(dijkstra && astar,"both search methods find a path");
if (Math.abs(dijkstra.cost-astar.cost) >= 1e-7) {
  console.error("A* diagnostic:", JSON.stringify({
    dijkstraCost:dijkstra.cost,
    astarCost:astar.cost,
    delta:astar.cost-dijkstra.cost,
    dijkstraVisited:dijkstra.visited,
    astarVisited:astar.visited,
    heuristicScale:graph.heuristicScale,
    maxSpeedKmh:graph.maxSpeedKmh,
    routeHead:astar.path.slice(0,12),
    routeTail:astar.path.slice(-12)
  },null,2));
}
assert(Math.abs(dijkstra.cost-astar.cost)<1e-7,
  "typed-state A* must preserve the optimal Dijkstra cost");
assert(astar.visited<dijkstra.visited,
  "geodesic A* should expand fewer states than zero-heuristic Dijkstra on this grid");
assert(astar.searchWorkspaceBytes>0);
console.log(JSON.stringify({
  nodes:graph.nodeCount,
  directedEdges:graph.edgeCount,
  dijkstraVisited:dijkstra.visited,
  astarVisited:astar.visited,
  visitedReductionPercent:Number(((1-astar.visited/dijkstra.visited)*100).toFixed(2)),
  dijkstraMs:Number((t1-t0).toFixed(2)),
  astarMs:Number((t2-t1).toFixed(2)),
  astarTypedWorkspaceBytes:astar.searchWorkspaceBytes
},null,2));
console.log("PASS: typed-state A* matches Dijkstra and reduces expanded states on the deterministic grid");
