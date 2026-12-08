(function(root,factory){
  const api=factory();
  if(typeof module==="object"&&module.exports)module.exports=api;
  if(root)root.NaviHttpRangeResume=api;
})(typeof window!=="undefined"?window:globalThis,function(){
  "use strict";

  function header(headers,name){
    if(headers&&typeof headers.get==="function")return headers.get(name);
    if(headers&&typeof headers==="object"){
      const key=Object.keys(headers).find(k=>k.toLowerCase()===name.toLowerCase());
      return key?headers[key]:null;
    }
    return null;
  }
  function isStrongETag(value){
    return typeof value==="string"&&/^"[^"\r\n]*"$/.test(value);
  }
  function parseContentRange(value){
    if(typeof value!=="string")return null;
    const match=/^bytes\s+(\d+)-(\d+)\/(\d+)$/i.exec(value.trim());
    if(!match)return null;
    const start=Number(match[1]),end=Number(match[2]),total=Number(match[3]);
    if(!Number.isSafeInteger(start)||!Number.isSafeInteger(end)||!Number.isSafeInteger(total)||start<0||end<start||total<=end)return null;
    return {start,end,total,length:end-start+1};
  }
  function classifyResponse(response,{offset,expectedSize,expectedETag}){
    const status=response&&response.status;
    const etag=header(response&&response.headers,"etag");
    const encoding=(header(response&&response.headers,"content-encoding")||"identity").trim().toLowerCase();
    if(status===416)return {action:"restart",reason:"range-not-satisfiable"};
    if(status===200)return {action:"full",etag:isStrongETag(etag)?etag:null,resumable:isStrongETag(etag)&&encoding==="identity"};
    if(status!==206)return {action:"error",reason:"unexpected-http-status",status};
    const range=parseContentRange(header(response.headers,"content-range"));
    if(encoding!=="identity")return {action:"restart",reason:"encoded-range-response"};
    if(!range||range.start!==offset||range.total!==expectedSize)return {action:"restart",reason:"invalid-content-range"};
    if(!isStrongETag(etag))return {action:"restart",reason:"missing-or-weak-etag"};
    if(expectedETag&&etag!==expectedETag)return {action:"restart",reason:"etag-changed"};
    return {action:"append",range,etag};
  }
  function concat(chunks,total){
    const output=new Uint8Array(total);
    let offset=0;
    for(const chunk of chunks){output.set(chunk,offset);offset+=chunk.byteLength;}
    return output;
  }
  async function readBody(response,onChunk){
    if(response.body&&typeof response.body.getReader==="function"){
      const reader=response.body.getReader();
      while(true){
        const item=await reader.read();
        if(item.done)break;
        const bytes=item.value instanceof Uint8Array?item.value:new Uint8Array(item.value);
        if(bytes.byteLength)await onChunk(bytes);
      }
      return;
    }
    if(typeof response.arrayBuffer==="function"){
      const bytes=new Uint8Array(await response.arrayBuffer());
      if(bytes.byteLength)await onChunk(bytes);
      return;
    }
    throw new TypeError("Response body is not readable");
  }
  async function digestMatches(bytes,expected,cryptoApi){
    if(!cryptoApi||!cryptoApi.subtle)throw new Error("Web Crypto SHA-256 is unavailable");
    const digest=await cryptoApi.subtle.digest("SHA-256",bytes);
    const actual=Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,"0")).join("");
    return actual===String(expected).toLowerCase();
  }

  function createResumableFetcher(options){
    const opts=options||{};
    const fetchImpl=opts.fetch||globalThis.fetch;
    const repository=opts.repository;
    const cryptoApi=opts.crypto||globalThis.crypto;
    if(typeof fetchImpl!=="function")throw new TypeError("Fetch implementation is required");
    if(!repository||typeof repository.getTransfer!=="function"||typeof repository.appendTransferChunk!=="function"||
       typeof repository.readTransfer!=="function"||typeof repository.clearTransfer!=="function") {
      throw new TypeError("Repository transfer methods are required");
    }

    async function fetchFile(file,context){
      const ctx=context||{};
      const {region,generation,url,signal}=ctx;
      if(!region||!generation||!url)throw new TypeError("region, generation, and URL are required");
      if(!file||!Number.isSafeInteger(file.size)||file.size<=0||! /^[a-f0-9]{64}$/i.test(file.sha256||""))throw new TypeError("A sized SHA-256 manifest file is required");
      let transfer=await repository.getTransfer(region,generation,file.key);
      let offset=transfer&&transfer.state?transfer.state.offset:0;
      let etag=transfer&&transfer.state?transfer.state.etag:null;
      if(!Number.isSafeInteger(offset)||offset<0||offset>file.size||offset>0&&!isStrongETag(etag)){
        await repository.clearTransfer(region,generation,file.key);transfer=null;offset=0;etag=null;
      }

      let response=null,assessment=null,attempt=0,localChunks=[],localSize=0,usingPersistent=false;
      while(attempt<3){
        const headers={};
        const useRange=offset>0&&isStrongETag(etag);
        if(useRange){headers.Range="bytes="+offset+"-";headers["If-Range"]=etag;}
        response=await fetchImpl(url,{method:"GET",headers,signal,cache:"no-store"});
        assessment=classifyResponse(response,{offset:useRange?offset:0,expectedSize:file.size,expectedETag:useRange?etag:null});

        if(assessment.action==="error"){
          const error=new Error("Unexpected HTTP status "+assessment.status);error.code="HTTP_STATUS";throw error;
        }
        if(assessment.action==="restart"){
          await repository.clearTransfer(region,generation,file.key);
          transfer=null;offset=0;etag=null;localChunks=[];localSize=0;usingPersistent=false;
          attempt++;
          if(response.status===200){
            assessment=classifyResponse(response,{offset:0,expectedSize:file.size,expectedETag:null});
            break;
          }
          continue;
        }
        if(assessment.action==="full"){
          if(useRange){
            await repository.clearTransfer(region,generation,file.key);
            transfer=null;offset=0;etag=null;localChunks=[];localSize=0;
          }
          usingPersistent=assessment.resumable;
          etag=assessment.etag;
          offset=0;
          break;
        }
        if(assessment.action==="append"){
          usingPersistent=true;
          etag=assessment.etag;
          break;
        }
      }
      if(!response||!assessment||assessment.action==="restart"||attempt>=3&&assessment.action!=="full"&&assessment.action!=="append"){
        throw new Error("Server did not provide a safe full or range response");
      }

      // A fresh full response may be used directly after an If-Range mismatch; never append it.
      let responseDone=false;
      while(!responseDone){
        const mode=assessment.action;
        const expectedStart=mode==="append"?assessment.range.start:0;
        const expectedSegmentLength=mode==="append"?assessment.range.length:file.size;
        let segmentBytes=0;
        const volatile=[];
        await readBody(response,async chunk=>{
          if(!usingPersistent&&typeof ctx.checkpoint==="function")await ctx.checkpoint();
          segmentBytes+=chunk.byteLength;
          if(segmentBytes>expectedSegmentLength)throw new Error("Response body exceeded its declared byte range");
          if(usingPersistent){
            const chunkOffset=(mode==="append"?expectedStart:0)+(segmentBytes-chunk.byteLength);
            await repository.appendTransferChunk(region,generation,file,chunkOffset,etag,chunk);
          }else{
            volatile.push(chunk.slice());
          }
        });
        if(segmentBytes!==expectedSegmentLength){
          await repository.clearTransfer(region,generation,file.key);
          throw new Error("Response body length did not match Content-Range or manifest size");
        }
        if(mode==="full"){
          if(usingPersistent){
            const state=await repository.getTransfer(region,generation,file.key);
            offset=state&&state.state?state.state.offset:0;
          }else{
            localChunks=volatile;localSize=segmentBytes;offset=segmentBytes;
          }
          responseDone=true;
        }else{
          offset=assessment.range.start+segmentBytes;
          if(offset>=file.size)responseDone=true;
          else{
            const nextHeaders={Range:"bytes="+offset+"-","If-Range":etag};
            response=await fetchImpl(url,{method:"GET",headers:nextHeaders,signal,cache:"no-store"});
            assessment=classifyResponse(response,{offset,expectedSize:file.size,expectedETag:etag});
            if(assessment.action!=="append"){
              await repository.clearTransfer(region,generation,file.key);
              if(assessment.action==="full"){
                usingPersistent=assessment.resumable;etag=assessment.etag;offset=0;continue;
              }
              // A late 416, changed ETag, or malformed 206 triggers one clean full GET.
              response=await fetchImpl(url,{method:"GET",headers:{},signal,cache:"no-store"});
              assessment=classifyResponse(response,{offset:0,expectedSize:file.size,expectedETag:null});
              if(assessment.action==="full"){
                usingPersistent=assessment.resumable;etag=assessment.etag;offset=0;continue;
              }
              if(assessment.action==="append"&&assessment.range.start===0){
                usingPersistent=true;etag=assessment.etag;offset=0;continue;
              }
              throw new Error("Range continuation failed validation after clean retry");
            }
          }
        }
      }

      let payload;
      if(usingPersistent){
        const state=await repository.getTransfer(region,generation,file.key);
        if(!state||!state.state||state.state.offset!==file.size)throw new Error("Persistent transfer is incomplete");
        payload=await repository.readTransfer(region,generation,file.key);
      }else{
        payload=concat(localChunks,localSize);
      }
      const bytes=payload instanceof Blob?new Uint8Array(await payload.arrayBuffer()):
        payload instanceof ArrayBuffer?new Uint8Array(payload):
        ArrayBuffer.isView(payload)?new Uint8Array(payload.buffer,payload.byteOffset,payload.byteLength):null;
      if(!bytes||bytes.byteLength!==file.size||!(await digestMatches(bytes,file.sha256,cryptoApi))){
        await repository.clearTransfer(region,generation,file.key);
        throw new Error("Downloaded file failed size or SHA-256 verification");
      }
      return {
        __naviDownloadResult:true,
        payload:payload instanceof Blob?payload:bytes,
        afterPersist:usingPersistent?()=>repository.clearTransfer(region,generation,file.key):async()=>{}
      };
    }
    return Object.freeze({fetchFile});
  }

  return Object.freeze({isStrongETag,parseContentRange,classifyResponse,createResumableFetcher});
});
