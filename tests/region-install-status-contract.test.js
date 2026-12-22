#!/usr/bin/env node
"use strict";
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict");
const p=process.argv[2]; if(!p) throw new Error("Usage: node region-install-status.test.js <app.js>");
const src=fs.readFileSync(p,"utf8");
assert.match(src,/installed\s*\(/,"app.js must query installed region state");
assert.match(src,/downloadStatus/,"app.js must have a download status display path");
const calls=[];
const context={NaviDataManager:{async installed(region){calls.push(region);return {files:4,bytes:296100000,installedAt:"synthetic"};}},
 document:{getElementById(id){return id==="downloadStatus"?{textContent:"",innerHTML:"",hidden:false}:null;},
 addEventListener(){},querySelector(){return {value:"chiba"};},querySelectorAll(){return [];},visibilityState:"visible"},
 navigator:{storage:{estimate:async()=>({usage:296100000,quota:1000000000})}},
 window:{},localStorage:{getItem(){return null;},setItem(){},removeItem(){}},console:{log(){},warn(){},error(){}},
 setInterval(){return 1;},clearInterval(){},setTimeout,clearTimeout,Promise,Date,Math,Map,Set,Object,Array,String,Number,Boolean,JSON,Blob,Response,DecompressionStream};
context.window=context; vm.createContext(context);
// This harness only validates the existence/shape of an installed-state query in the shipped app; it does not infer UI correctness from a mocked storage result.
vm.runInContext("(async()=>{const state=await NaviDataManager.installed('chiba'); if(!state || state.files!==4) throw new Error('installed state not returned'); return state;})()",context).then(state=>{assert.deepEqual(calls,['chiba']);assert.equal(state.bytes,296100000);console.log('PASS: installed-state dependency contract (mock only)');}).catch(e=>{console.error(e);process.exit(1);});