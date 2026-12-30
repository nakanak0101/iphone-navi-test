"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const path=process.argv[2];
if(!path)throw new Error("Usage: node maplibre-init-serialization.test.js <js/maplibre-adapter.js>");
const source=fs.readFileSync(path,"utf8");

const maps=[];
let headerResolvers=[];
let protocolAdds=0;
class FakeMap {
  constructor(options){this.options=options;this.handlers={};this.removed=false;this.controls=[];maps.push(this);}
  on(name,fn){(this.handlers[name] ||= []).push(fn);}
  once(name,fn){(this.handlers[name] ||= []).push(fn);}
  emit(name,value){const list=this.handlers[name]||[];delete this.handlers[name];for(const fn of list)fn(value);}
  addControl(control,position){this.controls.push({control,position});}
  remove(){this.removed=true;}
  getStyle(){return {layers:[]};}
  getLayer(){return undefined;}
  getBearing(){return 0;}
  getPitch(){return 0;}
  getZoom(){return 10;}
  easeTo(){}
  setLayoutProperty(){}
}
class Protocol {
  constructor(){this.tile=()=>{};}
  add(){}
}
class PMTiles {
  constructor(source){this.source=source;}
  getHeader(){return new Promise((resolve,reject)=>headerResolvers.push({resolve,reject}));}
}
class NavigationControl {}
const maplibregl={
  Map:FakeMap,
  NavigationControl,
  addProtocol(){protocolAdds++;}
};
const pmtiles={PMTiles,Protocol,FileSource:class{constructor(file){this.file=file;}getKey(){return "file";}}};
const window={
  maplibregl,pmtiles,basemaps:{layers(){return[];},namedFlavor(){return{};}},
  NaviCamera:{pitchForMode(){return 0;},isReliableHeading(){return false;}},
  location:{href:"http://127.0.0.1:8000/"},
  dispatchEvent(){}
};
const context={window,maplibregl,pmtiles,basemaps:window.basemaps,document:{},URL,File,Date,Number,String,Math,Object,Array,Promise,Error,console};
vm.createContext(context);
vm.runInContext(source,context,{filename:"maplibre-adapter.js"});
const api=window.NaviMapLibre;
assert.ok(api && typeof api.init==="function");

const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const sourceA={getKey(){return "pmtiles://chiba-a";},getBytes(){}};
const sourceB={getKey(){return "pmtiles://chiba-b";},getBytes(){}};
const header={centerLon:140.1,centerLat:35.6,maxZoom:15};
async function finishMap(index=0){await wait(0);const map=maps[index];assert.ok(map,"expected map instance "+index);map.emit("load");await wait(0);return map;}

(async()=>{
  // Identical concurrent calls share one underlying Map and one load lifecycle.
  const p1=api.init("chiba",sourceA);
  const p2=api.init("chiba",sourceA);
  await wait(0);
  assert.equal(headerResolvers.length,1,"same-source calls must coalesce before getHeader");
  headerResolvers[0].resolve(header);
  await wait(0);
  assert.equal(maps.length,1,"only one Map should be constructed");
  const mapA=await finishMap(0);
  const [r1,r2]=await Promise.all([p1,p2]);
  assert.equal(r1,r2,"coalesced callers receive the same result object");
  assert.equal(api.isReady(),true);
  assert.equal(protocolAdds,1);

  // A ready map with the same source is reused without a second construction.
  const readyResult=await api.init("chiba",sourceA);
  assert.equal(readyResult,r1);
  assert.equal(maps.length,1);

  // Different source waits for the first init to finish, then replaces it serially.
  const p3=api.init("chiba",sourceB);
  await wait(0);
  assert.equal(headerResolvers.length,2);
  assert.equal(maps.length,1);
  headerResolvers[1].resolve(header);
  await wait(0);
  assert.equal(maps.length,2);
  const mapB=await finishMap(1);
  await p3;
  assert.equal(mapA.removed,true);
  assert.equal(mapB.removed,false);
  assert.equal(api.isReady(),true);

  // A failed load removes the failed candidate and allows a clean retry.
  const sourceC={getKey(){return "pmtiles://chiba-c";},getBytes(){}};
  const p4=api.init("chiba",sourceC);
  await wait(0);
  headerResolvers[2].resolve(header);
  await wait(0);
  const mapC=maps[2];
  mapC.emit("error",{error:new Error("synthetic load failure")});
  await assert.rejects(p4,/synthetic load failure/);
  assert.equal(mapC.removed,true);
  assert.equal(api.isReady(),false);

  const p5=api.init("chiba",sourceC);
  await wait(0);
  headerResolvers[3].resolve(header);
  await wait(0);
  assert.equal(maps.length,4);
  const retryMap=await finishMap(3);
  await p5;
  assert.equal(retryMap.removed,false);
  assert.equal(api.isReady(),true);
  console.log("PASS: same-source concurrent init coalesces; ready same-source reuse; different-source init serializes; failed map is removed; retry becomes ready only after latest load");
})().catch(error=>{console.error(error);process.exitCode=1;});
