(function(root,factory){
  const api=factory();
  if(typeof module==="object"&&module.exports)module.exports=api;
  if(root)root.NaviStartupStageMetrics=api;
})(typeof window!=="undefined"?window:globalThis,function(){
  "use strict";
  const STAGES=Object.freeze([
    "package-read","graph-decode","graph-validate",
    "poi-read","poi-decode","poi-index",
    "address-read","address-decode","address-index",
    "route-ready","first-map-frame"
  ]);
  function now(perf){
    if(perf&&typeof perf.now==="function")return perf.now();
    return Date.now();
  }
  function createMetrics(options){
    const opts=options||{},perf=opts.performance||globalThis.performance;
    const records=[];
    async function measure(stage,details,operation){
      if(!STAGES.includes(stage))throw new TypeError("Unknown startup stage: "+stage);
      if(typeof operation!=="function")throw new TypeError("Stage operation is required");
      const start=now(perf);
      let value,error=null;
      try{value=await operation();}
      catch(e){error=e;throw e;}
      finally{
        const end=now(perf);
        records.push(Object.freeze({
          stage,
          durationMs:Math.max(0,end-start),
          byteLength:Number.isSafeInteger(details&&details.byteLength)?details.byteLength:null,
          decodedByteLength:Number.isSafeInteger(details&&details.decodedByteLength)?details.decodedByteLength:null,
          itemCount:Number.isSafeInteger(details&&details.itemCount)?details.itemCount:null,
          outcome:error?"error":"success"
        }));
      }
      return value;
    }
    function snapshot(){
      let heap=null;
      const memory=perf&&perf.memory;
      if(memory&&Number.isFinite(memory.usedJSHeapSize))heap=memory.usedJSHeapSize;
      return Object.freeze({
        stages:Object.freeze(records.slice()),
        totalMs:records.reduce((sum,r)=>sum+r.durationMs,0),
        usedJSHeapBytes:heap,
        heapMeasurement:heap===null?"unavailable-or-nonstandard":"performance.memory"
      });
    }
    return Object.freeze({measure,snapshot});
  }
  return Object.freeze({STAGES,createMetrics});
});
