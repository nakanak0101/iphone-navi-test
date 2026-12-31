"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");

const appDir=process.argv[2];
if(!appDir)throw new Error("Usage: node data-manager-deep-inspect.test.js <app-dir>");

function makeDb(seed){
  const records=new Map(seed||[]);
  const counters={writes:0,deletes:0,payloadGets:[],activePayloadGets:0,maxPayloadGets:0};
  const db={
    transaction(storeName,mode="readonly"){
      assert.equal(storeName,"assets");
      const tx={error:null,oncomplete:null,onerror:null,onabort:null};
      let pending=0,completionQueued=false,completed=false;
      const scheduleComplete=()=>{
        if(pending!==0||completionQueued||completed)return;
        completionQueued=true;
        setTimeout(()=>{
          completionQueued=false;
          if(pending!==0||completed)return;
          completed=true;tx.oncomplete?.();
        },0);
      };
      const store={
        get(key){
          pending++;
          const isPayload=String(key).startsWith("region:chiba:r170:")&&!String(key).endsWith(":meta")&&!String(key).includes(":chunk:");
          if(isPayload){counters.payloadGets.push(key);counters.activePayloadGets++;counters.maxPayloadGets=Math.max(counters.maxPayloadGets,counters.activePayloadGets);}
          const req={};
          setTimeout(()=>{
            req.result=records.get(key);
            req.onsuccess?.();
            if(isPayload)counters.activePayloadGets--;
            pending--;scheduleComplete();
          },2);
          return req;
        },
        getKey(key){
          pending++;
          const req={};
          setTimeout(()=>{
            req.result=records.has(key)?key:undefined;
            req.onsuccess?.();
            pending--;scheduleComplete();
          },1);
          return req;
        },
        put(value,key){assert.equal(mode,"readwrite");counters.writes++;records.set(key,value);},
        delete(key){assert.equal(mode,"readwrite");counters.deletes++;records.delete(key);}
      };
      tx.objectStore=()=>store;
      tx.abort=()=>{
        tx.error=new Error("aborted");
        setTimeout(()=>tx.onabort?.(),0);
      };
      return tx;
    }
  };
  return {db,records,counters};
}
function loadManager(database,catalogDoc){
  const requestOpen=()=>{
    const request={};
    setTimeout(()=>{request.result=database.db;request.onsuccess?.();},0);
    return request;
  };
  const context={
    window:{},indexedDB:{open:requestOpen},navigator:{},
    location:{href:"https://navi.test/",origin:"https://navi.test"},
    URL,Blob,File:class{},AbortController,Uint8Array,ArrayBuffer,
    Number,Object,Array,Set,Map,Promise,Math,Date,JSON,RegExp,String,
    crypto:{subtle:{async digest(){return new ArrayBuffer(32);}}},
    fetch:async()=>{
      const payload=JSON.stringify(catalogDoc||{regions:{}});
      return {ok:true,status:200,async json(){return catalogDoc||{regions:{}};},async text(){return payload;}};
    },console,setTimeout,clearTimeout
  };
  vm.createContext(context);
  vm.runInContext(fs.readFileSync(appDir+"/js/data-manager.js","utf8"),context,{filename:"js/data-manager.js"});
  return context.window.NaviDataManager;
}

(async()=>{
  const region="chiba",version="r170";
  const keys={
    routing:"region:chiba:r170:3:routing",
    poi:"region:chiba:r170:1:poi",
    addresses:"region:chiba:r170:2:addresses"
  };
  const sizes={poi:3,addresses:4,routing:6};
  const names={
    poi:"chiba-poi.json.gz",
    addresses:"chiba-addresses.json.gz",
    routing:"chiba-routing.json.gz"
  };
  const manifest={
    region,version,installedAt:1,
    files:[keys.routing,keys.addresses,keys.poi],
    assets:{routing:keys.routing,addresses:keys.addresses,poi:keys.poi}
  };
  const seed=[["region:chiba:manifest",manifest]];
  for(const kind of ["poi","addresses","routing"]){
    seed.push([keys[kind],new Blob(["x".repeat(sizes[kind])],{type:"application/gzip"})]);
    seed.push([keys[kind]+":meta",{name:names[kind],region,version,bytes:sizes[kind]}]);
  }
  const database=makeDb(seed),manager=loadManager(database);
  let result=await manager.inspectInstalledDeep(region);
  assert.equal(result.status,"complete");
  assert.equal(result.expectedFiles,3);
  assert.equal(result.checkedFiles,3);
  assert.equal(result.mismatchCount,0);
  assert.deepEqual(database.counters.payloadGets,[keys.poi,keys.addresses,keys.routing],
    "POI and addresses are inspected before the large routing Blob");
  assert.equal(database.counters.maxPayloadGets,1,"only one payload Blob is retrieved at a time");
  assert.equal(database.counters.writes,0);
  assert.equal(database.counters.deletes,0);

  // Old installed metadata may not have bytes yet. The deep check falls back
  // to the region catalog without reading Blob contents.
  const catalogDoc={regions:{chiba:{files:[
    {name:names.poi,bytes:sizes.poi},
    {name:names.addresses,bytes:sizes.addresses},
    {name:names.routing,bytes:sizes.routing}
  ]}}};
  const fallbackManager=loadManager(database,catalogDoc);
  const poiMeta=database.records.get(keys.poi+":meta");
  delete poiMeta.bytes;
  result=await fallbackManager.inspectInstalledDeep(region);
  assert.equal(result.status,"complete","catalog bytes are used when meta.bytes is absent");
  assert.equal(result.unverifiableCount,0);
  poiMeta.bytes=sizes.poi;

  // A truncated but present Blob is reported as a size mismatch, while the
  // lightweight inspectInstalled check still sees the same key as present.
  database.records.set(keys.poi,new Blob(["x".repeat(2)],{type:"application/gzip"}));
  assert.equal((await manager.inspectInstalled(region)).status,"complete",
    "the lightweight key/metadata check keeps its known no-payload-read behavior");
  database.counters.payloadGets.length=0;
  result=await manager.inspectInstalledDeep(region);
  assert.equal(result.status,"partial");
  assert.equal(result.mismatchCount,1);
  assert.equal(result.missingCount,0);
  assert.equal(database.counters.payloadGets[0],keys.poi);

  // Cancellation is observed between sequential asset reads and does not
  // write or delete anything.
  database.records.set(keys.poi,new Blob(["x".repeat(3)],{type:"application/gzip"}));
  database.counters.payloadGets.length=0;
  const controller=new AbortController();
  let aborted=false;
  result=await manager.inspectInstalledDeep(region,{
    signal:controller.signal,
    onProgress(value){if(!aborted&&value.checkedFiles===1){aborted=true;controller.abort();}}
  });
  assert.equal(result.status,"cancelled");
  assert.equal(result.cancelled,true);
  assert.equal(result.checkedFiles,1);
  assert.equal(database.counters.payloadGets.length,1,
    "cancellation stops before fetching the next normal asset");
  assert.equal(database.counters.maxPayloadGets,1);
  assert.equal(database.counters.writes,0);
  assert.equal(database.counters.deletes,0);
  console.log("PASS: sequential POI/address/routing Blob size verification; truncated Blob mismatch; light check unchanged; cancellation; no IDB writes/deletes; one payload at a time");
})().catch(error=>{console.error(error);process.exitCode=1;});
