(function(root,factory){
  const api=factory();
  if(typeof module==="object"&&module.exports)module.exports=api;
  if(root)root.NaviBlobStagingExperiment=api;
})(typeof window!=="undefined"?window:globalThis,function(){
  "use strict";

  function isBlob(value){
    return typeof Blob!=="undefined"&&value instanceof Blob;
  }

  function measurePayload(payload){
    if(isBlob(payload)){
      return Object.freeze({
        kind:"blob",
        byteLength:payload.size,
        materializesArrayBuffer:false
      });
    }
    if(payload instanceof ArrayBuffer){
      return Object.freeze({
        kind:"array-buffer",
        byteLength:payload.byteLength,
        materializesArrayBuffer:false
      });
    }
    if(ArrayBuffer.isView(payload)){
      return Object.freeze({
        kind:"typed-array",
        byteLength:payload.byteLength,
        materializesArrayBuffer:false
      });
    }
    throw new TypeError("Unsupported staged payload type");
  }

  async function verifyBlob(blob,expectedSha256,cryptoApi,chunkBytes){
    if(!isBlob(blob))throw new TypeError("A Blob payload is required");
    if(typeof expectedSha256!=="string"||! /^[a-f0-9]{64}$/i.test(expectedSha256))
      throw new TypeError("A valid SHA-256 digest is required");
    if(!cryptoApi||!cryptoApi.subtle||typeof cryptoApi.subtle.digest!=="function")
      throw new Error("Web Crypto SHA-256 is unavailable");

    const size=blob.size;
    const chunkSize=Number.isSafeInteger(chunkBytes)&&chunkBytes>0?chunkBytes:1024*1024;
    const report={
      kind:"blob-streaming-read-experiment",
      byteLength:size,
      chunkBytes:chunkSize,
      chunks:0,
      largestChunkBytes:0,
      // Web Crypto digest() accepts a complete BufferSource; this experiment
      // deliberately does not claim streaming SHA-256 support.
      requiresWholeFileDigestBuffer:true
    };

    const chunks=[];
    for(let offset=0;offset<size;offset+=chunkSize){
      const part=blob.slice(offset,Math.min(size,offset+chunkSize));
      const buffer=await part.arrayBuffer();
      const bytes=new Uint8Array(buffer);
      chunks.push(bytes);
      report.chunks++;
      report.largestChunkBytes=Math.max(report.largestChunkBytes,bytes.byteLength);
    }
    const joined=new Uint8Array(size);
    let cursor=0;
    for(const chunk of chunks){joined.set(chunk,cursor);cursor+=chunk.byteLength;}
    const digest=await cryptoApi.subtle.digest("SHA-256",joined);
    const actual=Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,"0")).join("");
    report.sha256Verified=actual===expectedSha256.toLowerCase();
    report.peakRetainedChunkBytes=chunks.reduce((sum,chunk)=>sum+chunk.byteLength,0);
    report.wholeFileAssemblyBytes=joined.byteLength;
    report.memoryNote="Chunked Blob reads are measured, but this Web Crypto digest path still reassembles the complete file. No production memory-saving claim.";
    if(!report.sha256Verified)throw new Error("Blob experiment SHA-256 mismatch");
    return Object.freeze(report);
  }

  async function stageBlob(repository,region,generation,file,blob){
    if(!repository||typeof repository.readMember!=="function"||
       typeof repository.stageAndCommit!=="function")
      throw new TypeError("A compatible package repository is required");
    if(!isBlob(blob))throw new TypeError("Blob payload is required");
    if(blob.size!==file.size)throw new Error("Blob size does not match manifest");
    const measurement=measurePayload(blob);
    return Object.freeze({measurement,blob});
  }

  return Object.freeze({measurePayload,verifyBlob,stageBlob});
});
