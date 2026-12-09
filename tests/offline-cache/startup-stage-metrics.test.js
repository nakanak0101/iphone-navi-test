import assert from "node:assert/strict";
import testFn from "node:test";
import Metrics from "../../experiments/navigation/startup-stage-metrics.js";

testFn("startup stage metrics isolates and records graph, POI and address stages",async()=>{
  let clock=10;
  const performance={now:()=>clock};
  const m=Metrics.createMetrics({performance});
  const stages=[
    ["package-read",{byteLength:100},()=>{clock+=2;return new Uint8Array(100);}],
    ["graph-decode",{decodedByteLength:900,itemCount:10},()=>{clock+=3;return {nodes:10};}],
    ["graph-validate",{itemCount:10},()=>{clock+=1;return true;}],
    ["poi-read",{byteLength:40},()=>{clock+=2;return new Uint8Array(40);}],
    ["poi-decode",{decodedByteLength:200,itemCount:3},()=>{clock+=1;return [];}],
    ["poi-index",{itemCount:3},()=>{clock+=4;return new Map();}],
    ["address-read",{byteLength:20},()=>{clock+=1;return new Uint8Array(20);}],
    ["address-decode",{decodedByteLength:50,itemCount:2},()=>{clock+=1;return [];}],
    ["address-index",{itemCount:2},()=>{clock+=2;return new Map();}]
  ];
  for(const [stage,details,operation] of stages)await m.measure(stage,details,operation);
  const result=m.snapshot();
  assert.equal(result.stages.length,9);
  assert.equal(result.totalMs,17);
  assert(result.stages.every(r=>r.outcome==="success"&&Number.isFinite(r.durationMs)));
  assert.equal(result.stages.find(r=>r.stage==="graph-decode").itemCount,10);
  assert.equal(result.usedJSHeapBytes,null);
  assert.equal(result.heapMeasurement,"unavailable-or-nonstandard");
});
