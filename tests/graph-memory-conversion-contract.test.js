"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");

const appDir = process.argv[2];
if (!appDir) throw new Error("Usage: node graph-memory-conversion-contract.test.js <app-dir>");
const context={window:{},Math,Map,Set,Object,Number,String,Array,Error};
vm.createContext(context);
for(const file of ["js/osm-graph.js","js/router.js"]) {
  vm.runInContext(fs.readFileSync(path.join(appDir,file),"utf8"),context,{filename:file});
}
const O=context.window.NaviOSMGraph;
const R=context.window.NaviRouter;
assert(O && R);
function makeRaw() {
  return {
    schemaVersion:3,region:"memory-repeat-contract",
    metadata:{restrictionRelationsFound:1,turnRestrictionsCompiled:1},
    nodes:{A:{lon:139,lat:35},B:{lon:139.001,lat:35},C:{lon:139.002,lat:35}},
    edges:[
      {from:"A",to:"B",km:0.1,speed:30,way_id:"a"},
      {from:"B",to:"C",km:0.1,speed:30,way_id:"b"}
    ],
    turnRestrictions:[{viaNode:"B",fromWay:"a",toWay:"b",kind:"no"}]
  };
}
const normal=makeRaw(),normalNodes=normal.nodes,normalEdges=normal.edges;
const graphNormal=O.toGraph(normal);
assert.strictEqual(normal.nodes,normalNodes,"default conversion preserves raw node input");
assert.strictEqual(normal.edges,normalEdges,"default conversion preserves raw edge input");
assert.equal(R.findPath(graphNormal,"A","C","shortest"),null,"turn restriction remains enforced");
const consume=makeRaw();
const graphConsume=O.toGraph(consume,{consume:true});
assert.equal(consume.nodes,null,"consume mode releases source nodes");
assert.equal(consume.edges,null,"consume mode releases source edges");
assert.equal(graphConsume.turnRestrictions.length,1);
assert.equal(R.findPath(graphConsume,"A","C","shortest"),null,"consume mode must not weaken turn restrictions");
const clean=makeRaw(); clean.turnRestrictions=[];
const cleanGraph=O.toGraph(clean,{consume:true});
const route=R.findPath(cleanGraph,"A","C","shortest");
assert(route && route.path.join(",")==="A,B,C");
console.log("PASS: normal/consume API contracts preserve input ownership and identical route restriction semantics");
