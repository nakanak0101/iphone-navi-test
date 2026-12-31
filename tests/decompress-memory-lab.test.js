"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const zlib=require("node:zlib");
const htmlPath=process.argv[2];
if(!htmlPath)throw new Error("Usage: node decompress-memory-lab.test.js <decompress-memory-lab.html>");
const html=fs.readFileSync(htmlPath,"utf8");
const match=html.match(/<script>([\s\S]*?)<\/script>/);
assert.ok(match,"inline memory lab script exists");
const source=match[1];
for(const token of ['id="sourceMode"','value="network"','value="saved" disabled','id="resultMatrix"']) {
  assert.ok(html.includes(token),"missing UI: "+token);
}
for(const token of [
  'NaviDataManager.inspectInstalled(REGION)',
  'NaviDataManager.getAsset(REGION, ASSET_KEY)',
  'new Response(blob.stream().pipeThrough(new DecompressionStream("gzip"))).text()',
  'persistCheckpoint(activeMode, activeSource, bytes, false)'
])assert.ok(source.includes(token),"missing contract: "+token);
assert.ok(source.includes('cache: "no-store"'));
assert.ok(source.includes('const CHECKPOINT = 32 * 1024 * 1024'));
assert.ok(source.includes('const RESULTS_KEY = "iphone-navi:decompress-results:v1"'));
assert.ok(!/putAsset|deleteKeys|NaviDataManager\.remove/.test(source),
  "manual experiment must not write/delete installed assets");

const sample=JSON.stringify({
  schemaVersion:3,
  nodes:{n1:{lon:140.1,lat:35.6},n2:{lon:140.2,lat:35.7}},
  edges:[{from:"n1",to:"n2"},{from:"n2",to:"n1"}]
});
const compressed=zlib.gzipSync(Buffer.from(sample,"utf8"));
const expectedExpanded=Buffer.byteLength(sample,"utf8");
const savedBlob=new Blob([compressed],{type:"application/gzip"});

function makeHarness(inspectionStatus="complete"){
  const nodes=new Map(),records=new Map(),events=[];
  let gets=0,networkFetches=0;
  const boot={schemaVersion:1,region:"chiba",phase:"decompress",attemptedAt:123,buildId:"abc123def456"};
  records.set("iphone-navi:graph-boot:v1",JSON.stringify(boot));
  const localStorage={
    getItem(k){return records.has(k)?records.get(k):null;},
    setItem(k,v){records.set(k,String(v));},
    removeItem(k){records.delete(k);}
  };
  const makeNode=(id)=>({
    id,disabled:false,hidden:false,value:id==="sourceMode"?"network":"",
    _textContent:"",style:{},classList:{add(){}},children:[],listeners:{},
    get textContent(){return this._textContent;},
    set textContent(value){this._textContent=String(value);if(value==="")this.children=[];},
    addEventListener(type,fn){this.listeners[type]=fn;},
    appendChild(child){this.children.push(child);},
    querySelector(){return this.savedOption || (this.savedOption={disabled:true});}
  });
  const document={
    getElementById(id){if(!nodes.has(id))nodes.set(id,makeNode(id));return nodes.get(id);},
    createElement(){return makeNode("td")}
  };
  const sourceSelect=document.getElementById("sourceMode");
  sourceSelect.savedOption={disabled:true};
  const appData={
    async inspectInstalled(){return {status:inspectionStatus,expectedFiles:4,presentFiles:inspectionStatus==="complete"?4:2,missingCount:inspectionStatus==="complete"?0:2};},
    async getAsset(){gets++;return savedBlob;}
  };
  const window={NAVI_BUILD_ID:"abc123def456",DecompressionStream,NaviDataManager:appData};
  const fetcher=async(url,options)=>{
    networkFetches++;
    assert.equal(url,"./data/regions/chiba/chiba-routing.json.gz");
    assert.equal(options.cache,"no-store");
    return new Response(compressed,{status:200,headers:{"content-length":String(compressed.length)}});
  };
  const context={
    window,document,localStorage,location:{search:""},URLSearchParams,navigator:{clipboard:{async writeText(){}}},
    performance,Response,TransformStream,DecompressionStream,TextDecoder,Blob,Uint8Array,ArrayBuffer,
    Number,Object,Array,Set,Math,Date,JSON,Promise,setTimeout,clearTimeout,console,confirm:()=>true,
    fetch:fetcher
  };
  vm.createContext(context);
  vm.runInContext(source,context,{filename:"decompress-memory-lab.html"});
  return {api:window.NaviDecompressMemoryLab,nodes,records,sourceSelect,savedOption:sourceSelect.savedOption,events,appData,
    get gets(){return gets;},get networkFetches(){return networkFetches;}};
}

(async()=>{
  const h=makeHarness("complete");
  await h.api.refreshSavedSourceAvailability();
  assert.equal(h.savedOption.disabled,false,"complete installed data enables saved Blob source");

  const runButton=async(mode,source)=>{
    h.sourceSelect.value=source;
    const button=h.nodes.get("run"+mode);
    assert.ok(button&&button.listeners.click,"run button handler exists: "+mode);
    await button.listeners.click();
  };
  for(const mode of ["E1","E2","E3","E4","E5"])await runButton(mode,"network");
  for(const mode of ["E1","E2","E3","E4","E5"])await runButton(mode,"saved");

  const rows=h.api.readResults();
  assert.equal(rows.length,10,"result matrix records all five modes for both sources");
  for(const row of rows){
    assert.equal(row.status,"complete");
    assert.equal(row.expandedBytes,expectedExpanded);
    assert.ok(["network","saved"].includes(row.source));
    assert.ok(["E1","E2","E3","E4","E5"].includes(row.mode));
    assert.equal(JSON.stringify(row).includes("140.1"),false);
    assert.equal(JSON.stringify(row).includes("n1"),false);
  }
  assert.equal(h.gets,5,"saved source reads one routing Blob per saved-source run");
  assert.equal(h.networkFetches,5,"network source fetches once per network-mode run");
  assert.equal(h.nodes.get("resultMatrix").children.length,12,"table shows six modes across two source cells");
  const last=h.api.readPreviousCheckpoint();
  assert.equal(last.mode,"E5");
  assert.equal(last.source,"saved");
  assert.equal(last.complete,true);
  assert.equal(last.buildId,"abc123def456");
  const boot=JSON.parse(h.records.get("iphone-navi:graph-boot:v1"));
  assert.equal(boot.phase,"decompress");
  assert.equal(boot.decompressExperiment.source,"saved");
  assert.equal(boot.decompressExperiment.expandedBytes,expectedExpanded);

  const p=makeHarness("partial");
  await p.api.refreshSavedSourceAvailability();
  assert.equal(p.savedOption.disabled,true,"partial install disables saved source");
  assert.match(p.nodes.get("savedSourceStatus").textContent,/一部のみ/);
  await assert.rejects(()=>p.api.executeMode("E1","saved"),/完全ではありません/);
  assert.equal(p.gets,0,"partial mode does not open or materialize a Blob");

  const missing=makeHarness("missing");
  await missing.api.refreshSavedSourceAvailability();
  assert.equal(missing.savedOption.disabled,true,"missing install disables saved source");
  assert.match(missing.nodes.get("savedSourceStatus").textContent,/ありません/);

  const checkpointRecord=JSON.parse(h.records.get("iphone-navi:decompress-experiment:v1"));
  assert.equal(checkpointRecord.source,"saved");
  assert.equal(checkpointRecord.schemaVersion,3);
  assert.equal(checkpointRecord.expandedBytes,expectedExpanded);
  assert.equal(JSON.stringify(checkpointRecord).includes("140.1"),false);
  console.log("PASS: E1-E5 for network and IndexedDB Blob sources; exact app-style Blob text path; 32 MiB source-aware checkpoints; complete/partial/missing gating; 10-result matrix; no IndexedDB writes/deletes or content output");
})().catch(error=>{console.error(error);process.exitCode=1;});
