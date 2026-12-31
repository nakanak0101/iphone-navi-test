"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = process.argv[2];
if (!path) throw new Error("Usage: node tests/maplibre-memory-release.test.js <maplibre-adapter.js>");
const source = fs.readFileSync(path,"utf8");

let removeProtocolCalls=0, addProtocolCalls=0, mapRemoveCalls=0, mapCreateCalls=0;
const registry=new Map();
class FakeProtocol {
  constructor(){ this.tiles=new Map(); this.tile=()=>Promise.resolve(null); }
  add(archive){ this.tiles.set(archive.source.getKey(),archive); }
}
class FakeArchive {
  constructor(src){ this.source=src; }
  async getHeader(){ return {centerLon:140.1,centerLat:35.6,maxZoom:14}; }
}
class FakeMap {
  constructor(){
    mapCreateCalls++;
    this.removed=false; this.handlers=new Map(); this.layers=[];
    setTimeout(()=>this.handlers.get("load")?.(),0);
  }
  on(type,fn){this.handlers.set(type,fn);}
  once(type,fn){this.handlers.set(type,fn);}
  off(type,fn){if(this.handlers.get(type)===fn)this.handlers.delete(type);}
  remove(){this.removed=true;mapRemoveCalls++;}
  addControl(){}
  getStyle(){return {layers:this.layers};}
  getLayer(){return null;}
  addLayer(layer){this.layers.push(layer);}
  setLayoutProperty(){}
  easeTo(){}
  getBearing(){return 0;}
  getPitch(){return 0;}
  getZoom(){return 10;}
}
const maplibregl={
  Map:FakeMap,
  NavigationControl:class{},
  addProtocol(name,fn){addProtocolCalls++;registry.set(name,fn);},
  removeProtocol(name){removeProtocolCalls++;registry.delete(name);}
};
const pmtiles={PMTiles:FakeArchive,Protocol:FakeProtocol,FileSource:class{}};
const ctx={
  window:null,
  document:{},
  URL,
  File:class{},
  setTimeout,clearTimeout,
  maplibregl,pmtiles,
  basemaps:{layers:()=>[],namedFlavor:()=>({})},
  NaviCamera:{pitchForMode:()=>0}
};
ctx.window=ctx;
ctx.window.maplibregl=maplibregl;
ctx.window.pmtiles=pmtiles;
ctx.window.basemaps=ctx.basemaps;
ctx.window.NaviCamera=ctx.NaviCamera;
ctx.window.location={href:"https://example.invalid/"};
ctx.window.cancelAnimationFrame=()=>{};
vm.createContext(ctx);
vm.runInContext(source,ctx,{filename:path});
const adapter=ctx.window.NaviMapLibre;
(async()=>{
  assert.equal(typeof adapter.releaseForMemoryTest,"function");
  const early=await adapter.releaseForMemoryTest();
  assert.equal(early.released,false);
  assert.equal(early.reason,"not-ready","release without active map must fail closed");

  const byteSource={getBytes(){return Promise.resolve(new Uint8Array(0));},getKey(){return "fixture.pmtiles";}};
  await adapter.init("chiba",byteSource);
  assert.equal(adapter.isReady(),true);
  assert.equal(mapCreateCalls,1);
  assert.equal(addProtocolCalls,1);

  const released=await adapter.releaseForMemoryTest();
  assert.equal(released.released,true);
  assert.equal(released.protocolUnregistered,true);
  assert.equal(adapter.isReady(),false);
  assert.equal(mapRemoveCalls,1);
  assert.equal(removeProtocolCalls,1);
  assert.equal(registry.has("pmtiles"),false);

  await adapter.init("chiba",byteSource);
  assert.equal(adapter.isReady(),true,"the current normal init path recreates MapLibre after E7 release");
  assert.equal(mapCreateCalls,2);
  assert.equal(addProtocolCalls,2);
  console.log("PASS: E7 release waits for init, removes the live map and PMTiles protocol/archive references, marks MapLibre not-ready, and normal init rebuilds it");
})().catch(error=>{console.error(error);process.exitCode=1;});
