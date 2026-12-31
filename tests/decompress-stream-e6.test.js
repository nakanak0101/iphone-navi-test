"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const zlib = require("node:zlib");
const path = require("node:path");
const htmlPath = process.argv[2];
const converterPath = process.argv[3];
if (!htmlPath || !converterPath) throw new Error("Usage: node tests/decompress-stream-e6.test.js <lab.html> <converter.js>");
const html = fs.readFileSync(htmlPath,"utf8");
const match = html.match(/<script>([\s\S]*?)<\/script>/);
assert.ok(match,"lab inline script exists");
const api = require(converterPath);

function fixture() {
  const nodes = {
    "10001": {lon:139.1,lat:35.1},
    "10002": {lon:139.2,lat:35.2},
    "10003": {lon:139.3,lat:35.3}
  };
  const edges = [
    {from:"10001",to:"10002",km:1.1,speed:40,highway:"residential",name:"千葉通り",way_id:"w1",layer:"0",toll:false,bridge:"no",tunnel:"no"},
    {from:"10002",to:"10003",km:1.2,speed:30,highway:"service",name:"駅前通り",way_id:"w2",layer:"0",toll:false,bridge:"no",tunnel:"no"},
    {from:"10003",to:"10001",km:1.3,speed:30,highway:"residential",name:"千葉通り",way_id:"w1",layer:"0",toll:false,bridge:"no",tunnel:"no"}
  ];
  const json = JSON.stringify({schemaVersion:3,region:"chiba",nodes,edges,turnRestrictions:[],metadata:{fixture:true}});
  const compressed = zlib.gzipSync(Buffer.from(json,"utf8"));
  return {
    blob:new Blob([compressed],{type:"application/gzip"}),
    metadata:{schemaVersion:1,dataSchemaVersion:3,region:"chiba",asset:"chiba-routing",
      sourcePath:"data/regions/chiba/chiba-routing.json.gz",compressedBytes:compressed.length,
      compressedSha256:"0".repeat(64),expandedBytes:Buffer.byteLength(json),nodeCount:3,edgeCount:3,wayCount:2,
      nameCount:3,highwayCount:2,metadataSource:"synthetic-test"},
    expandedBytes:Buffer.byteLength(json)
  };
}
function harness(metaOverride={}) {
  const f=fixture(), records=new Map();
  records.set("iphone-navi:graph-boot:v1",JSON.stringify({schemaVersion:1,region:"chiba",phase:"decompress",attemptedAt:1,buildId:"abc123def456"}));
  const localStorage={
    getItem(k){return records.has(k)?records.get(k):null;},
    setItem(k,v){records.set(k,String(v));},
    removeItem(k){records.delete(k);}
  };
  const nodes=new Map();
  function makeNode(id) {
    return {id,value:id==="sourceMode"?"network":"",disabled:false,style:{},classList:{add(){}},children:[],listeners:{},_text:"",
      get textContent(){return this._text;},set textContent(v){this._text=String(v);},
      addEventListener(type,fn){this.listeners[type]=fn;},
      appendChild(child){this.children.push(child);},
      querySelector(){return this.savedOption||(this.savedOption={disabled:true});}
    };
  }
  const document={
    getElementById(id){if(!nodes.has(id))nodes.set(id,makeNode(id));return nodes.get(id);},
    createElement(tag){return makeNode(tag);}
  };
  const sourceSelect=document.getElementById("sourceMode");
  sourceSelect.savedOption={disabled:true};
  let reads=0,writes=0,deletes=0;
  const dataManager={
    async inspectInstalled(){return {status:"complete",expectedFiles:4,presentFiles:4,missingCount:0};},
    async getAsset(region,key){reads++;assert.equal(region,"chiba");assert.equal(key,"chiba-routing");return f.blob;},
    async putAsset(){writes++;throw new Error("must not write");},
    async remove(){deletes++;throw new Error("must not delete");}
  };
  const window={NAVI_BUILD_ID:"abc123def456",NaviDataManager:dataManager,NaviV3Stream:api};
  const fetcher=async(url,options)=>{
    assert.equal(url,"./decompress-memory-lab-meta.json");
    assert.equal(options.cache,"no-store");
    return new Response(JSON.stringify({...f.metadata,...metaOverride}),{status:200,headers:{"content-type":"application/json"}});
  };
  const context={window,document,localStorage,location:{search:""},URLSearchParams,navigator:{clipboard:{async writeText(){}}},
    performance,Response,TransformStream,DecompressionStream,TextDecoder,TextEncoder,Blob,Uint8Array,ArrayBuffer,
    Number,Object,Array,Set,Math,Date,JSON,Promise,setTimeout,clearTimeout,console,confirm:()=>true,fetch:fetcher};
  vm.createContext(context);
  vm.runInContext(match[1],context,{filename:"decompress-memory-lab.html"});
  return {api:window.NaviDecompressMemoryLab,sourceSelect,records,nodes,f,fetcher,
    get reads(){return reads;},get writes(){return writes;},get deletes(){return deletes;}};
}
(async()=>{
  const good=harness();
  await good.api.refreshSavedSourceAvailability();
  assert.equal(good.sourceSelect.value,"saved","saved IndexedDB source becomes the default when complete");
  const result=await good.api.executeMode("E6","saved",good.fetcher);
  assert.equal(result.mode,"E6");
  assert.equal(result.status,"complete");
  assert.equal(result.expectedMatch,true);
  assert.equal(result.nodeCount,3);
  assert.equal(result.edgeCount,3);
  assert.equal(result.wayCount,2);
  assert.equal(result.expandedBytes,good.f.expandedBytes);
  const checkpoint=good.api.readPreviousCheckpoint();
  assert.equal(checkpoint.schemaVersion,3);
  assert.equal(checkpoint.mode,"E6");
  assert.equal(checkpoint.source,"saved");
  assert.equal(checkpoint.expandedBytes,good.f.expandedBytes);
  assert.equal(checkpoint.nodeCount,3);
  assert.equal(checkpoint.edgeCount,3);
  assert.equal(checkpoint.complete,true);
  assert.ok(checkpoint.heartbeatAt>=checkpoint.startedAt);
  assert.equal(checkpoint.elapsedThroughHeartbeatMs,checkpoint.heartbeatAt-checkpoint.startedAt);
  assert.equal(good.reads,1);
  assert.equal(good.writes,0);
  assert.equal(good.deletes,0);
  const boot=JSON.parse(good.records.get("iphone-navi:graph-boot:v1"));
  assert.equal(boot.decompressExperiment.mode,"E6");
  assert.equal(boot.decompressExperiment.nodeCount,3);
  assert.equal(boot.decompressExperiment.edgeCount,3);

  const bad=harness({edgeCount:4});
  await bad.api.refreshSavedSourceAvailability();
  await assert.rejects(()=>bad.api.executeMode("E6","saved",bad.fetcher),/count-or-array-validation-mismatch/);
  assert.equal(bad.api.readPreviousCheckpoint().complete,false,"mismatched candidate is not marked complete");
  assert.equal(bad.writes,0);
  assert.equal(bad.deletes,0);
  await assert.rejects(()=>bad.api.executeMode("E6","network",bad.fetcher),/保存済みIndexedDB Blob専用/);
  console.log("PASS: E6 reads only the installed IndexedDB Blob; validates counts and typed-array structure; records checkpoint heartbeat; rejects mismatches; performs no IndexedDB writes or deletes");
})().catch(error=>{console.error(error);process.exitCode=1;});
