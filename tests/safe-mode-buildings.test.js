#!/usr/bin/env node
"use strict";
const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const appPath = process.argv[2];
const expectedFlag = process.argv[3] || "buildings3d";
if (!appPath) throw new Error("Usage: node safe-mode-buildings.test.js <app.js>");
const source = fs.readFileSync(appPath,"utf8");
const start = source.indexOf("async function loadOfflineMapOnly");
assert.ok(start >= 0,"loadOfflineMapOnly must exist");
const brace = source.indexOf("{",start);
let depth=0,end=-1,quote=null,escape=false,lineComment=false,blockComment=false;
for(let i=brace;i<source.length;i++){
 const c=source[i],n=source[i+1];
 if(lineComment){if(c==="\n") lineComment=false;continue;}
 if(blockComment){if(c==="*"&&n==="/"){blockComment=false;i++;}continue;}
 if(quote){if(escape){escape=false;continue;}if(c==="\\"){escape=true;continue;}if(c===quote)quote=null;continue;}
 if(c==="/"&&n==="/"){lineComment=true;i++;continue;}
 if(c==="/"&&n==="*"){blockComment=true;i++;continue;}
 if(c==="'"||c==='"'||c==="`"){quote=c;continue;}
 if(c==="{") depth++; else if(c==="}"&&--depth===0){end=i+1;break;}
}
assert.ok(end>brace,"could not isolate loadOfflineMapOnly function");
const fn=source.slice(start,end);
const match=fn.match(/NaviMapLibre\.setBuildingsEnabled\(\s*([A-Za-z_$][\w$]*)\s*\)/);
assert.ok(match,"loadOfflineMapOnly must configure 3D buildings");
assert.equal(match[1],expectedFlag,"loadOfflineMapOnly building flag mismatch");
if (expectedFlag === "building3d") {
  console.log("PASS: baseline Safe Mode function contains the known singular building flag");
  process.exit(0);
}
const elements = new Map();
const $ = id => { if (!elements.has(id)) elements.set(id,{hidden:false,style:{},textContent:""}); return elements.get(id); };
const context={
  buildings3d:true, viewMode:"2d", followHeading:false, $, status(){},
  NaviDataManager:{async getPMTilesSource(){return {url:"pmtiles://synthetic"};}},
  NaviMapLibre:{
    calls:[], available(){return true;}, async init(){return {buildingsAvailable:true};},
    setViewMode(){}, setFollowHeading(){}, setBuildingsEnabled(v){this.calls.push(v);}, isReady(){return true;}
  },
  NaviMap:{}, document:{getElementById:$}, window:{},
  console:{warn(){},error(){},log(){}}, setTimeout,clearTimeout,Promise,Date,Math,Object,Array,String,Number,Boolean,Map,Error
};
vm.createContext(context);
vm.runInContext(fn,context,{filename:appPath});
(async()=>{
  const ok=await context.loadOfflineMapOnly("chiba");
  assert.equal(ok,true);
  assert.deepEqual(context.NaviMapLibre.calls,[true]);
  assert.equal($("mapLibre").hidden,false);
  assert.equal($("mapCanvas").style.visibility,"hidden");
  console.log("PASS: loadOfflineMapOnly Proxy harness receives declared buildings3d and completes map-only setup");
})().catch(e=>{console.error(e);process.exit(1);});
