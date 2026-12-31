// Browser-contract and chunk-boundary tests for the schema-v3 streaming converter.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const file = process.argv[2] || path.join(__dirname,"..","prototypes","v3-stream-converter.js");
const ctx = { TextDecoder, Uint8Array, Float64Array, Int32Array, Uint32Array, Float32Array, Int8Array,
  Map, Math, Number, JSON, Error, String, Array, Object, parseInt };
ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(file,"utf8"),ctx);
assert.equal(ctx.Buffer,undefined,"converter must not require Buffer");
assert.equal(ctx.require,undefined,"converter must not require require");
const create = ctx.NaviV3Stream.createV3StreamConverter;
const nodes = {};
for (let i=0;i<301;i++) nodes[String(1000000001+i*17)] = {lon:139.1+i/100000,lat:35.1+i/100000};
const ids = Object.keys(nodes);
const edges = [];
for (let i=0;i<1500;i++) edges.push({from:ids[i%ids.length],to:ids[(i*7+1)%ids.length],km:0.25+(i%100)/1000,
  speed:40,highway:"residential",name:i%2 ? "平和通り, \\"Main\\"" : "back\\slash",way_id:String(500+i%31),bridge:"no",tunnel:"no",layer:"0",toll:false});
const doc = {schemaVersion:3,region:"test",nodes,edges,turnRestrictions:[{viaNode:ids[0],restriction:"no_left_turn"}],metadata:{nodeCount:ids.length}};
const bytes = new TextEncoder().encode(JSON.stringify(doc));
function run(chunkSize) {
  const progress=[];
  const c=create({nodeBatch:37,edgeBatch:53,progressBytes:2000,onProgress:p=>progress.push({...p})});
  for(let i=0;i<bytes.length;i+=chunkSize)c.push(bytes.subarray(i,Math.min(bytes.length,i+chunkSize)));
  return {graph:c.finish(),progress};
}
for(const chunkSize of [1,3,17,257,4096,65536]) {
  const {graph,progress}=run(chunkSize);
  assert.equal(graph.nodeCount,ids.length);
  assert.equal(graph.edgeCount,edges.length);
  assert.equal(graph.wayCount,31);
  assert.equal(graph.turnRestrictions.length,1);
  assert.equal(graph.metadata.nodeCount,ids.length);
  assert.equal(graph.edgeStart.length,graph.nodeCount+1);
  assert.equal(graph.edgeStart[graph.nodeCount],graph.edgeCount);
  assert.ok(progress.length>0);
  assert.ok(progress.every((p,i)=>i===0||p.expandedBytes>progress[i-1].expandedBytes));
  assert.equal(progress[progress.length-1].expandedBytes,bytes.length);
  assert.equal(progress[progress.length-1].nodes,graph.nodeCount);
  assert.equal(progress[progress.length-1].edges,graph.edgeCount);
  for(let i=0;i<graph.edgeCount;i++){
    assert.ok(graph.edgeTo[i]<graph.nodeCount);
    assert.ok(Number.isFinite(graph.km[i]));
    assert.ok(graph.name[i]<graph.names.length);
    assert.ok(graph.way[i]<graph.wayCount);
  }
}
const whitespace=JSON.stringify(doc).replace('"nodes":{','"nodes": {');
assert.throws(()=>{const c=create();c.push(new TextEncoder().encode(whitespace));c.finish();},/unsupported nodes layout/);
assert.throws(()=>{const c=create();c.push(new TextEncoder().encode(JSON.stringify({schemaVersion:3,edges,nodes})));c.finish();},/unknown node/);
assert.throws(()=>{const c=create();c.push(bytes.subarray(0,bytes.length-10));c.finish();},/truncated/);
console.log("PASS: browser-safe converter, 1-byte chunks, variable chunk sizes, typed arrays, names, metadata, checkpoints and fail-closed contracts");
