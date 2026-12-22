#!/usr/bin/env node
"use strict";
const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const appPath = process.argv[2];
if (!appPath) throw new Error("Usage: node safe-mode-buildings.test.js <app.js>");
const source = fs.readFileSync(appPath,"utf8");
assert.match(source,/\b(?:let|const|var)\b[^;]*\bbuildings3d\s*=/s,"buildings3d setting must be declared");
assert.doesNotMatch(source,/setBuildingsEnabled\(\s*building3d\s*\)/,"singular building3d typo remains");
assert.doesNotMatch(source,/(?<![A-Za-z0-9_$])building3d(?![A-Za-z0-9_$])/,"standalone building3d identifier remains");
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
assert.equal(match[1],"buildings3d","loadOfflineMapOnly must use declared buildings3d variable");
const context={buildings3d:true,NaviMapLibre:{calls:[],setBuildingsEnabled(v){this.calls.push(v);},isReady(){return true;}},NaviMap:{},document:{getElementById(){return {hidden:false,style:{}};}},window:{},console:{warn(){},error(){},log(){}},setTimeout,clearTimeout,Promise,Date,Math,Object,Array,String,Number,Boolean};
vm.createContext(context);
vm.runInContext(fn,context,{filename:appPath});
(async()=>{await context.loadOfflineMapOnly();assert.deepEqual(context.NaviMapLibre.calls,[true]);console.log("PASS: loadOfflineMapOnly Proxy harness receives declared buildings3d value");})().catch(e=>{console.error(e);process.exit(1);});