"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const { performance } = require("node:perf_hooks");

const appDir = process.argv[2];
if (!appDir) throw new Error("Usage: node router-surface-probe.test.js <app-dir>");
const routerPath = path.join(appDir, "js/router.js");
const graphPath = path.join(appDir, "js/osm-graph.js");
assert(fs.existsSync(routerPath), "V1.6.1 archive must contain js/router.js");
assert(fs.existsSync(graphPath), "V1.6.1 archive must contain js/osm-graph.js");

const window = {};
const context = { window, console, Math, Map, Set, Object, Number, String, Array, Error, TypeError,
  performance, setTimeout, clearTimeout, Promise };
vm.createContext(context);
vm.runInContext(fs.readFileSync(graphPath, "utf8"), context, { filename: graphPath });
vm.runInContext(fs.readFileSync(routerPath, "utf8"), context, { filename: routerPath });

const router = window.NaviRouter || context.NaviRouter;
const graphApi = window.NaviOSMGraph || context.NaviOSMGraph;
assert(router, "router.js must expose NaviRouter");
assert(graphApi, "osm-graph.js must expose NaviOSMGraph");

const routerMethods = Object.keys(router).filter(k => typeof router[k] === "function").sort();
const graphMethods = Object.keys(graphApi).filter(k => typeof graphApi[k] === "function").sort();
const source = fs.readFileSync(routerPath, "utf8");
const evidence = {
  hasFindPath: typeof router.findPath === "function",
  hasPathStats: typeof router.pathStats === "function",
  hasPrepareGraph: typeof router.prepareGraph === "function",
  sourceMentionsMaxVisitedStates: /maxVisitedStates|maxExpandedStates|maxSearchStates/.test(source),
  sourceMentionsAbortSignal: /AbortSignal|signal\\.aborted|throwIfAborted/.test(source),
  sourceMentionsDeadline: /deadline|timeBudget|maxDuration|timeoutMs/.test(source),
  sourceMentionsRetry: /retry|fallback|budgetExceeded|searchBudgetExceeded/i.test(source)
};
assert(evidence.hasFindPath, "production router must expose findPath for the next controlled route benchmark");

function makeLinearGraph(nodeCount) {
  const nodes = Object.create(null), edges = [];
  for (let i = 0; i < nodeCount; i++) {
    const id = String(i);
    nodes[id] = { id, lon: 139 + i * 0.0001, lat: 35 };
    if (i > 0) {
      const prev = String(i - 1);
      edges.push({ from: prev, to: id, km: 0.01, speed: 50, way_id: "way-" + (Math.floor(i / 100) % 7) });
      edges.push({ from: id, to: prev, km: 0.01, speed: 50, way_id: "way-" + (Math.floor(i / 100) % 7) });
    }
  }
  return graphApi.toGraph({ schemaVersion: 3, region: "linear-route-profile",
    nodes, edges, turnRestrictions: [], metadata: {} });
}
function makeBranchGraph(layers, fanout) {
  const nodes = Object.create(null), edges = [];
  const id=(layer,index)=>"n"+layer+"_"+index;
  for (let l=0;l<=layers;l++) for(let k=0;k<fanout;k++) {
    const key=id(l,k);
    nodes[key]={id:key,lon:139+l*0.001,lat:35+k*0.000001};
  }
  for(let l=0;l<layers;l++) for(let a=0;a<fanout;a++) for(let b=0;b<fanout;b++) {
    const from=id(l,a),to=id(l+1,b);
    edges.push({from,to,km:0.1+(a===b?0:0.01),speed:50,way_id:"branch-"+a+"-"+b});
  }
  return graphApi.toGraph({schemaVersion:3,region:"branch-route-profile",nodes,edges,turnRestrictions:[],metadata:{}});
}
function timeQuery(graph,start,goal,cost) {
  const before=performance.now();
  const result=router.findPath(graph,start,goal,cost);
  const duration=performance.now()-before;
  const stats=result ? router.pathStats(graph,result) : null;
  const route = Array.isArray(result?.path) ? result.path : null;
  if (result) assert(route && route.length >= 1, "findPath must return a result with a path array");
  return { durationMs:Number(duration.toFixed(3)), found:!!result,
    routeNodeCount:route?.length||0, visitedStates:Number.isFinite(result?.visited)?result.visited:null,
    resultCost:result?.cost??null, stats:stats||null,
    resultKeys:result&&typeof result==="object"?Object.keys(result).sort():[] };
}
const linearCases=[];
for(const n of [1000,5000,10000,25000]) {
  const graph=makeLinearGraph(n);
  const one=timeQuery(graph,"0",String(n-1),"shortest");
  const two=timeQuery(graph,"0",String(n-1),"fastest");
  assert(one.found && two.found, "linear long-route fixture must remain reachable at "+n+" nodes");
  linearCases.push({nodes:n,directedEdges:(n-1)*2,shortest:one,fastest:two});
}
const branchingCases=[];
for (const [layers,fanout] of [[35,5],[60,10],[80,16]]) {
  const graph=makeBranchGraph(layers,fanout);
  const query=timeQuery(graph,"n0_0","n"+layers+"_"+(fanout-1),"shortest");
  assert(query.found, "branching route fixture must remain reachable at "+layers+"/"+fanout);
  // A valid node ID in a disconnected component forces a full reachable-component
  // exhaustion; a missing ID would be rejected before the search starts.
  const disconnectedKey="isolated-target";
  graph.nodes[disconnectedKey]={id:disconnectedKey,lon:140,lat:36};
  graph.adjacency[disconnectedKey]=[];
  const disconnected=timeQuery(graph,"n0_0",disconnectedKey,"shortest");
  assert.equal(disconnected.found,false,"disconnected target must remain no-route");
  const missing=timeQuery(graph,"n0_0","absent-target","shortest");
  assert.equal(missing.found,false,"missing target ID must remain no-route");
  branchingCases.push({layers,fanout,nodeCount:(layers+1)*fanout,
    directedEdges:layers*fanout*fanout,query,disconnected,missing,
    noRouteDiagnostics:"current findPath returns null without visited-state stats for both disconnected and missing target"});
}
console.log(JSON.stringify({
  pass:true,archiveVersion:fs.readFileSync(path.join(appDir,"VERSION.txt"),"utf8").trim(),
  routerMethods,graphMethods,evidence,
  syntheticRouteProfiles:{linear:linearCases,branching:branchingCases},
  note:"Node host timing on synthetic graphs only. No search-state budget, timeout, abort, retry, Chiba production route or iPhone Safari claim. No production source modified."
},null,2));
