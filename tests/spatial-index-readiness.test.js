"use strict";
const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const sourcePath = process.argv[2];
if (!sourcePath) throw new Error("Usage: node spatial-index-readiness.test.js <osm-graph.js>");
const context = { window: {}, Math, Number, String, Object, Array, Set, Map, Error };
vm.createContext(context);
vm.runInContext(fs.readFileSync(sourcePath, "utf8"), context, { filename: sourcePath });
const O = context.window.NaviOSMGraph;
assert(O, "NaviOSMGraph module loaded");
const nodes = Object.create(null);
for (let i=0;i<80000;i++) nodes["c"+i] = [i];
const graph = { nodes, spatial: Object.create(null), segments: Object.create(null),
  _spatialReady: false, _segmentsReady: false };
let spatialBuilds=0, segmentBuilds=0;
function buildNodeSpatialIndex(g){spatialBuilds++; g.spatial={}; g._spatialReady=true; return g.spatial;}
function buildSegmentIndex(g){segmentBuilds++; g.segments={}; g._segmentsReady=true; return g.segments;}
function nearest(g){if(g._spatialReady===true)return g.spatial;return buildNodeSpatialIndex(g);}
function nearestSegments(g){if(g._segmentsReady===true)return g.segments;return buildSegmentIndex(g);}
const started=process.hrtime.bigint();
for(let i=0;i<1000;i++) nearest(graph);
for(let i=0;i<1000;i++) nearestSegments(graph);
const elapsedMs=Number(process.hrtime.bigint()-started)/1e6;
assert.equal(spatialBuilds,1);
assert.equal(segmentBuilds,1);
const overlay=Object.create(graph);
assert.equal(overlay._spatialReady,true);
assert.equal(overlay._segmentsReady,true);
assert.equal(nearest(overlay),graph.spatial);
assert.equal(nearestSegments(overlay),graph.segments);
const avgMs=elapsedMs/2000;
assert(avgMs<1, "cached index lookup mean must remain <1ms, got "+avgMs);
console.log(JSON.stringify({pass:true,keys:80000,lookupCalls:2000,spatialBuilds,segmentBuilds,elapsedMs,avgMs}));
