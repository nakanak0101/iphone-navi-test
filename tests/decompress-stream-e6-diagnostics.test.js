"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const zlib = require("node:zlib");
const path = require("node:path");

const root = path.join(__dirname, "..");
const labPath = process.argv[2] || path.join(root,"tools","decompress-memory-lab.html");
const converterPath = process.argv[3] || path.join(root,"prototypes","v3-stream-converter.js");
const DIAG_KEY = "iphone-navi:decompress-e6-diagnostic:v1";
const CHECKPOINT_KEY = "iphone-navi:decompress-experiment:v1";
const html = fs.readFileSync(labPath,"utf8");
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)];
assert.ok(scripts.length,"lab inline script exists");
const inline = scripts[scripts.length-1][1];
const converterApi = require(converterPath);
const NativeDecompressionStream = globalThis.DecompressionStream;

function makeFixture({ malformedNodes = false, badGzip = false } = {}) {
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
  let json = JSON.stringify({schemaVersion:3,region:"chiba",nodes,edges,turnRestrictions:[],metadata:{fixture:true}});
  if (malformedNodes) json = json.replace('"nodes":{','"nodes":{ ');
  const bytes = Buffer.from(json,"utf8");
  const compressed = badGzip ? Buffer.from("not-a-gzip-stream") : zlib.gzipSync(bytes);
  return {
    json, bytes, compressed,
    blob: new Blob([compressed],{type:"application/gzip"}),
    metadata: {
      schemaVersion:1,dataSchemaVersion:3,region:"chiba",asset:"chiba-routing",
      sourcePath:"data/regions/chiba/chiba-routing.json.gz",
      compressedBytes:compressed.length,compressedSha256:"0".repeat(64),
      catalogFingerprintMatch:true,expandedBytes:bytes.length,nodeCount:3,edgeCount:3,wayCount:2,
      nameCount:3,highwayCount:2,builderCountsVerified:true
    }
  };
}
function makeHarness(options = {}) {
  const fixture = makeFixture(options.fixture || {});
  const values = new Map();
  const elements = new Map();
  const listeners = new Map();
  const diagnosticFailures = new Map();
  const diagnosticWrites = [];
  for (const spec of options.failDiagnosticWrites || []) {
    diagnosticFailures.set(spec, (diagnosticFailures.get(spec) || 0) + 1);
  }
  let getAssetCalls=0, writes=0, deletes=0, decompressionStreamCreations=0;
  const noop=()=>{};
  function element(id) {
    return {
      id, value:id==="sourceMode"?"saved":"", disabled:false, style:{}, dataset:{},
      classList:{add:noop,remove:noop,toggle:noop}, children:[], textContent:"",
      addEventListener(type,fn){listeners.set(id+":"+type,fn);},
      appendChild(child){this.children.push(child);},
      querySelector(){return {disabled:false};},
      setAttribute:noop
    };
  }
  const document = {
    getElementById(id){if(!elements.has(id))elements.set(id,element(id));return elements.get(id);},
    createElement(){return element("created");},
    querySelector(){return element("query");},
    querySelectorAll(){return [];}
  };
  const localStorage = {
    getItem(key){return values.has(key)?values.get(key):null;},
    setItem(key,value){
      if (key === DIAG_KEY) {
        let record = null;
        try { record = JSON.parse(String(value)); } catch (_) {}
        const signature = String(record && record.stage) + ":" + String(record && record.chunkCount);
        const remaining = diagnosticFailures.get(signature) || 0;
        diagnosticWrites.push({
          stage: record && record.stage,
          chunkCount: record && record.chunkCount,
          success: remaining === 0
        });
        if (remaining > 0) {
          diagnosticFailures.set(signature, remaining - 1);
          throw new Error("injected diagnostic localStorage failure");
        }
      }
      values.set(key,String(value));
    },
    removeItem(key){values.delete(key);}
  };
  const dataManager = {
    async inspectInstalled(){return {status:"complete",expectedFiles:4,presentFiles:4,missingCount:0};},
    async getAsset(region,key){
      getAssetCalls++;
      assert.equal(region,"chiba");
      assert.equal(key,"chiba-routing");
      return fixture.blob;
    },
    async putAsset(){writes++;throw new Error("E6 must not write IndexedDB");},
    async remove(){deletes++;throw new Error("E6 must not delete IndexedDB");}
  };
  const window = {NAVI_BUILD_ID:"e6diagtest01",NaviDataManager:dataManager};
  if (!options.noConverter) {
    window.NaviV3Stream = options.converterApi || converterApi;
  }
  const fetcher = options.fetcher || (async (url,init)=>{
    assert.equal(url,"./decompress-memory-lab-meta.json");
    assert.equal(init.cache,"no-store");
    return {ok:true,async json(){return fixture.metadata;}};
  });
  let DS = NativeDecompressionStream;
  if (options.noDecompressionStream) DS = undefined;
  else if (options.chunkedDecompression) {
    DS = class {
      constructor(format) {
        assert.equal(format,"gzip");
        decompressionStreamCreations++;
        const bytes = fixture.bytes;
        const pieces = 3;
        this.readable = new ReadableStream({
          start(controller) {
            const step = Math.ceil(bytes.length / pieces);
            for (let offset=0; offset<bytes.length; offset+=step) {
              controller.enqueue(bytes.subarray(offset,Math.min(bytes.length,offset+step)));
            }
            controller.close();
          }
        });
        this.writable = new WritableStream({write(){}});
      }
    };
  } else if (DS) {
    DS = class extends NativeDecompressionStream {
      constructor(format){decompressionStreamCreations++;super(format);}
    };
  }
  const context = {
    window,document,localStorage,location:{search:""},URLSearchParams,
    navigator:{clipboard:{async writeText(){}}},
    performance:{now:()=>Date.now(),memory:undefined},
    Blob,Response,TransformStream,DecompressionStream:DS,TextDecoder,TextEncoder,
    Uint8Array,ArrayBuffer,Float64Array,Int32Array,Uint32Array,Float32Array,Int8Array,
    Number,Object,Array,Set,Map,Math,Date,JSON,Promise,Error,RangeError,TypeError,
    parseInt,fetch:fetcher,confirm:()=>true,setTimeout,clearTimeout,
    console:{log:noop,warn:noop,error:noop}
  };
  context.window.window=context.window;
  // The page's script uses window for the app API and global constructors for streams.
  context.window.NAVI_BUILD_ID="e6diagtest01";
  context.window.NaviDataManager=dataManager;
  vm.createContext(context);
  vm.runInContext(inline,context,{filename:"decompress-memory-lab.inline.js"});
  return {
    api:context.window.NaviDecompressMemoryLab,
    fixture,values,fetcher,
    get getAssetCalls(){return getAssetCalls;},
    get writes(){return writes;},
    get deletes(){return deletes;},
    get decompressionStreamCreations(){return decompressionStreamCreations;},
    diagnosticWrites,
    async prepare(){await context.window.NaviDecompressMemoryLab.refreshSavedSourceAvailability();},
    diag(){return JSON.parse(values.get(DIAG_KEY)||"null");},
    checkpoint(){return JSON.parse(values.get(CHECKPOINT_KEY)||"null");}
  };
}

(async()=>{
  // Baseline: actual browser-safe converter and real E6 inline page logic complete the synthetic v3 fixture.
  {
    const h=makeHarness();
    await h.prepare();
    const result=await h.api.executeMode("E6","saved",h.fetcher);
    const d=h.diag();
    assert.equal(result.status,"complete");
    assert.equal(result.expectedMatch,true);
    assert.equal(d.status,"complete");
    assert.equal(d.stage,"complete");
    assert.equal(d.nodeCount,3);
    assert.equal(d.edgeCount,3);
    assert.equal(d.expandedBytes,h.fixture.bytes.length);
    assert.equal(h.decompressionStreamCreations,2,"the diagnostics-only PR intentionally preserves the existing openSource plus converter stream setup");
    assert.equal(h.getAssetCalls,1);
    assert.equal(h.writes,0);
    assert.equal(h.deletes,0);
  }

  // T1b: failed diagnostic persistence must not advance the durable watermark; retry on the next chunk.
  {
    const h=makeHarness({
      chunkedDecompression:true,
      failDiagnosticWrites:["converter-push:1","reader-read:1"]
    });
    await h.prepare();
    const result=await h.api.executeMode("E6","saved",h.fetcher);
    assert.equal(result.status,"complete");
    assert.equal(h.diag().status,"complete");
    const attempts=h.diagnosticWrites.filter(x=>
      (x.stage==="converter-push" || x.stage==="reader-read") && x.chunkCount >= 1);
    assert.deepEqual(attempts.slice(0,3),[
      {stage:"converter-push",chunkCount:1,success:false},
      {stage:"reader-read",chunkCount:1,success:false},
      {stage:"converter-push",chunkCount:2,success:true}
    ]);
    assert.equal(attempts.some(x=>x.stage==="converter-push" && x.chunkCount===3),false,
      "after a successful retry, sub-checkpoint chunks must not trigger extra diagnostic writes");
    assert.equal(h.writes,0);
    assert.equal(h.deletes,0);
  }

  // T2: converter global missing. The device-like zero-progress shape is now distinguishable.
  {
    const h=makeHarness({noConverter:true});
    await h.prepare();
    await assert.rejects(()=>h.api.executeMode("E6","saved",h.fetcher));
    const d=h.diag();
    assert.equal(d.status,"failed");
    assert.equal(d.failedStage,"converter-global-check");
    assert.equal(d.errorName,"TypeError");
    assert.equal(d.receivedExpandedBytes,0);
  }

  // T3: metadata request fails, distinguishable from converter-global and stream failures.
  {
    const h=makeHarness({fetcher:async()=>({ok:false})});
    await h.prepare();
    await assert.rejects(()=>h.api.executeMode("E6","saved",h.fetcher));
    const d=h.diag();
    assert.equal(d.failedStage,"metadata-fetch");
    assert.equal(d.errorName,"Error");
    assert.equal(d.receivedExpandedBytes,0);
  }

  // T4: a constructor allocation failure is identified at converter-create.
  {
    const failingApi={createV3StreamConverter(){throw new RangeError("injected allocation failure");}};
    const h=makeHarness({converterApi:failingApi});
    await h.prepare();
    await assert.rejects(()=>h.api.executeMode("E6","saved",h.fetcher));
    const d=h.diag();
    assert.equal(d.failedStage,"converter-create");
    assert.equal(d.errorName,"RangeError");
    assert.equal(d.receivedExpandedBytes,0);
  }

  // T5: the real converter rejects an unsupported nodes layout during the first push.
  {
    const h=makeHarness({fixture:{malformedNodes:true}});
    await h.prepare();
    await assert.rejects(()=>h.api.executeMode("E6","saved",h.fetcher));
    const d=h.diag();
    assert.equal(d.failedStage,"converter-push");
    assert.equal(d.status,"failed");
    assert.equal(d.errorName,"Error");
    assert.ok(d.receivedExpandedBytes>0);
    assert.ok(d.lastChunkBytes>0);
    assert.equal(d.chunkCount,1);
    assert.equal(d.expandedBytes,0,"parser progress must remain distinct from decompressor bytes received");
  }

  // T6: DecompressionStream API missing is detected before a reader is created.
  {
    const h=makeHarness({noDecompressionStream:true});
    await h.prepare();
    await assert.rejects(()=>h.api.executeMode("E6","saved",h.fetcher));
    const d=h.diag();
    assert.equal(d.failedStage,"gzip-stream-create");
    assert.equal(d.errorName,"Error");
  }

  // T7: invalid gzip fails during reader.read, not at converter construction.
  {
    const h=makeHarness({fixture:{badGzip:true}});
    await h.prepare();
    await assert.rejects(()=>h.api.executeMode("E6","saved",h.fetcher));
    const d=h.diag();
    assert.equal(d.failedStage,"reader-read");
    assert.ok(["TypeError","OperationError","UnknownError"].includes(d.errorName));
  }

  console.log("PASS: E6 stage diagnostics distinguish converter missing, metadata failure, allocation failure, first-push parse failure, missing gzip API and invalid gzip; success preserves the baseline stream setup and never writes/deletes IndexedDB");
})().catch(error=>{console.error(error);process.exitCode=1;});
