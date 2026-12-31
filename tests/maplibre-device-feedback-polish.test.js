"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync(process.argv[2], "utf8");
let activeMap = null;
const clock = { now: 1000 };
class FakeDate extends Date { static now() { return clock.now; } }
const frames = new Map(); let frameId = 0;
function stepFrame() { const batch=[...frames.entries()]; frames.clear(); for(const [,fn] of batch) fn(clock.now); }
class MockMap {
  constructor(options) {
    activeMap=this; this.sources=new Map(); this.layers=new Map(); this.handlers=new Map();
    this.easeCalls=[]; this.zoom=options.zoom||12; this.pitch=options.pitch||0; this.bearing=options.bearing||0;
  }
  addControl() {}
  on(n,fn) { const a=this.handlers.get(n)||[]; a.push(fn); this.handlers.set(n,a); }
  once(n,fn) { if(n==="load") queueMicrotask(fn); else this.on(n,fn); }
  off(n,fn) { this.handlers.set(n,(this.handlers.get(n)||[]).filter(x=>x!==fn)); }
  getStyle() { return {layers:[]}; }
  getLayer(id) { return this.layers.get(id)||null; }
  getSource(id) { return this.sources.get(id)||null; }
  addSource(id,v) { this.sources.set(id,{...v,setData(d){this.data=d;}}); }
  addLayer(v) { this.layers.set(v.id,v); }
  hasImage() { return false; } addImage() {}
  getCenter() { return {lng:140.1,lat:35.6}; }
  getZoom() { return this.zoom; } getBearing() { return this.bearing; }
  easeTo(o) { this.easeCalls.push({...o}); if(Number.isFinite(o.pitch))this.pitch=o.pitch; if(Number.isFinite(o.bearing))this.bearing=o.bearing; }
  remove() {}
}
const maplibregl={Map:MockMap,NavigationControl:class{},addProtocol(){}};
class Protocol { constructor(){this.tile=()=>{};} add(){} }
class PMTiles { async getHeader(){return {centerLon:140.1,centerLat:35.6,maxZoom:16};} }
const camera={
  pitchForMode:m=>m==="3d"?56:0,
  isReliableHeading:(h,s)=>Number.isFinite(h)&&Number.isFinite(s)&&s>=1.5,
  normalizeBearing:v=>((v%360)+360)%360,
  shortestBearingDelta:(a,b)=>((b-a+540)%360)-180,
  smoothBearing(a,b,w){return this.normalizeBearing(a+this.shortestBearingDelta(a,b)*w);}
};
const window={
  location:{href:"https://navi.test/"},maplibregl,
  pmtiles:{Protocol,PMTiles,FileSource:class{}},
  basemaps:{layers(){return[];},namedFlavor(){return{};}},NaviCamera:camera,dispatchEvent(){},
  requestAnimationFrame(fn){const id=++frameId;frames.set(id,fn);return id;},
  cancelAnimationFrame(id){frames.delete(id);}
};
const ctx2d={beginPath(){},moveTo(){},lineTo(){},closePath(){},fill(){},stroke(){},getImageData(){return {width:64,height:64};}};
const document={createElement(){return {getContext(){return ctx2d;}};}};
vm.runInNewContext(source,{window,maplibregl,pmtiles:window.pmtiles,basemaps:window.basemaps,document,URL,Event,Date:FakeDate,Math,Number,Object,Array,Promise,setTimeout,clearTimeout,queueMicrotask,console});
(async()=>{
  const bytes={getBytes(){return new Uint8Array([1]);},getKey(){return "test";}};
  await window.NaviMapLibre.init("chiba",bytes);
  const api=window.NaviMapLibre,map=activeMap;
  api.setFollowHeading(true); map.pitch=37;
  const before=map.easeCalls.length;
  api.setGps(140.1001,35.6001,90,12,{center:false});
  assert.equal(map.pitch,37,"GPS updates must preserve manually chosen pitch");
  assert.equal(map.easeCalls.length,before+1);
  assert.equal(Object.hasOwn(map.easeCalls.at(-1),"pitch"),false);
  clock.now+=500;
  api.setGps(140.1002,35.6002,100,12,{center:false});
  const src=map.getSource("gps-point"), initial=src.data.geometry.coordinates.slice();
  assert.ok(frames.size>0);
  clock.now+=225; stepFrame();
  const middle=src.data.geometry.coordinates;
  assert.ok(middle[0]>140.1001&&middle[0]<140.1002);
  assert.ok(middle[1]>35.6001&&middle[1]<35.6002);
  clock.now+=225; stepFrame();
  assert.ok(Math.abs(src.data.geometry.coordinates[0]-140.1002)<1e-10);
  assert.equal(frames.size,0);
  clock.now+=500; api.setGps(140.1003,35.6003,110,12,{center:false});
  clock.now+=80; stepFrame();
  clock.now+=100; api.setGps(140.1004,35.6004,120,12,{center:false});
  assert.equal(frames.size,1,"new fix cancels old animation");
  clock.now+=200; stepFrame();
  assert.ok(Math.abs(src.data.geometry.coordinates[0]-140.1004)<1e-10);
  api.setViewMode("3d"); assert.equal(map.pitch,56);
  console.log("PASS: GPS preserves pitch; visual marker interpolates and cancels stale frames; explicit 3D pitch remains");
})().catch(e=>{console.error(e);process.exit(1);});
