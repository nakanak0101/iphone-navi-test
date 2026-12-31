"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync(process.argv[2], "utf8");
const panel = { open:true, addEventListener(){} };
const output = { textContent:"" };
const nodes = new Map([
  ["diagnosticsPanel",panel],["gpsDiagnosticsOutput",output],
  ["diagnosticsOutput",{textContent:""}],["diagnosticsHeap",{textContent:""}],
  ["diagnosticsBuild",{textContent:""}],["refreshDiagnostics",{addEventListener(){}}],
  ["copyGpsDiagnostics",{textContent:"",addEventListener(){}}],
  ["mapLibre",{hidden:false,style:{}}],["mapCanvas",{hidden:true,style:{}}]
]);
const window={performance:{now:()=>1},NaviOSMGraph:null,NaviRouter:null,addEventListener(){},dispatchEvent(){},NAVI_BUILD_ID:"0658a052137f"};
const navigator={geolocation:{},permissions:null,serviceWorker:null,clipboard:{async writeText(){}}};
vm.runInNewContext(source,{
  window,navigator,document:{getElementById:id=>nodes.get(id)||null},
  fetch:async()=>({ok:false}),performance:window.performance,
  setTimeout,clearTimeout,Promise,Date,Math,Number,String,Object,Array,JSON,Reflect,console
},{filename:"stage-diagnostics.js"});
const api=window.NaviDiagnostics;
assert.ok(api && typeof api.markerFailureReason==="function" && typeof api.markerStatusLabel==="function");
const set=(g,k,v)=>assert.equal(api.setProbe(g,k,v),true, g+"."+k);
set("gps","callbacks",1);set("gps","accuracyM",4);set("gps","branch","maplibre");
set("map","ready",true);set("map","gpsSource",true);set("map","gpsLayer",true);
set("map","markerOnScreen",true);set("map","markerRendered",null);
let snap=api.probeSnapshot();
assert.equal(api.markerFailureReason(snap),"render-pending");
assert.equal(api.markerStatusLabel(snap),"確認待ち");
assert.ok(output.textContent.includes("マーカー描画: 確認待ち"));
set("map","markerRendered",false);
snap=api.probeSnapshot();
assert.equal(api.markerFailureReason(snap),"not-rendered");
assert.equal(api.markerStatusLabel(snap),"NG");
set("map","markerRendered",true);
assert.equal(api.markerStatusLabel(api.probeSnapshot()),"OK");
set("map","markerOnScreen",false);
assert.equal(api.markerFailureReason(api.probeSnapshot()),"off-screen");
assert.equal(api.markerStatusLabel(api.probeSnapshot()),"画面外");
set("gps","callbacks",0);
assert.equal(api.markerStatusLabel(api.probeSnapshot()),"未測位");

set("boot","lastPhase","decompress");
set("boot","failureCount",15);
set("boot","failurePhase","decompress");
set("boot","failureCode","incomplete-at-phase");
set("boot","phaseAgeMs",42000);
assert.equal(api.probeSnapshot().boot.phaseAgeMs,42000);
assert.equal(api.setProbe("boot","failureCode","TypeError: coordinates"),false);
assert.equal(api.setProbe("boot","phaseAgeMs",140.1),false);
const copied=output.textContent;
for(const forbidden of ["140.1","35.6","longitude","latitude","coordinates","error.message"])
  assert.equal(copied.includes(forbidden),false,"diagnostics must not include "+forbidden);
console.log("PASS: marker state distinguishes pending, rendered, missing render, off-screen and no-fix; boot probes accept only safe enums and bounded durations");
