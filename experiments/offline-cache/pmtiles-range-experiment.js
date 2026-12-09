(function(root,factory){
  const api=factory();
  if(typeof module==="object"&&module.exports)module.exports=api;
  if(root)root.NaviPMTilesRangeExperiment=api;
})(typeof window!=="undefined"?window:globalThis,function(){
  "use strict";
  const HEADER_BYTES=127;
  const MAGIC=[80,77,84,105,108,101,115,3];
  function bytesOf(value){
    if(value instanceof Uint8Array)return value;
    if(value instanceof ArrayBuffer)return new Uint8Array(value);
    if(ArrayBuffer.isView(value))return new Uint8Array(value.buffer,value.byteOffset,value.byteLength);
    throw new TypeError("PMTiles data must be a byte buffer");
  }
  function safeRange(offset,length,total){
    if(!Number.isSafeInteger(offset)||!Number.isSafeInteger(length)||!Number.isSafeInteger(total)||
       offset<0||length<=0||total<=0||offset+length>total)throw new RangeError("Invalid PMTiles byte range");
    return Object.freeze({start:offset,length,end:offset+length-1,total});
  }
  function readU64(view,offset){
    const value=view.getBigUint64(offset,true);
    if(value>BigInt(Number.MAX_SAFE_INTEGER))throw new RangeError("PMTiles offset exceeds safe integer range");
    return Number(value);
  }
  function parseHeader(input,archiveSize){
    const bytes=bytesOf(input);
    if(bytes.byteLength!==HEADER_BYTES)throw new Error("PMTiles header must be exactly 127 bytes");
    for(let i=0;i<MAGIC.length;i++)if(bytes[i]!==MAGIC[i])throw new Error("Invalid PMTiles magic");
    const v=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
    const version=bytes[7];
    if(version!==3)throw new Error("Unsupported PMTiles version");
    const header={
      version,archiveSize,
      rootDirectoryOffset:readU64(v,8),
      rootDirectoryLength:readU64(v,16),
      jsonMetadataOffset:readU64(v,24),
      jsonMetadataLength:readU64(v,32),
      leafDirectoryOffset:readU64(v,40),
      leafDirectoryLength:readU64(v,48),
      tileDataOffset:readU64(v,56),
      tileDataLength:readU64(v,64),
      addressedTiles:readU64(v,72),
      tileEntries:readU64(v,80),
      clustered:bytes[88]===1,
      internalCompression:bytes[89],
      tileCompression:bytes[90],
      tileType:bytes[91],
      minZoom:bytes[92],
      maxZoom:bytes[93],
      minLonE7:v.getInt32(94,true),
      minLatE7:v.getInt32(98,true),
      maxLonE7:v.getInt32(102,true),
      maxLatE7:v.getInt32(106,true)
    };
    if(!Number.isSafeInteger(archiveSize)||archiveSize<=0)throw new TypeError("Archive size is required");
    const ranges=[
      safeRange(header.rootDirectoryOffset,header.rootDirectoryLength,archiveSize),
      safeRange(header.jsonMetadataOffset,Math.max(header.jsonMetadataLength,1),archiveSize),
    ];
    if(header.leafDirectoryLength)safeRange(header.leafDirectoryOffset,header.leafDirectoryLength,archiveSize);
    if(header.tileDataLength)safeRange(header.tileDataOffset,header.tileDataLength,archiveSize);
    if(header.minZoom>header.maxZoom||header.maxZoom>30)throw new Error("Invalid PMTiles zoom range");
    if(header.minLonE7>header.maxLonE7||header.minLatE7>header.maxLatE7)throw new Error("Invalid PMTiles bounds");
    return Object.freeze(header);
  }
  function resolveDirectoryEntry(entry,header){
    if(!entry||!header)throw new TypeError("Directory entry and header are required");
    if(entry.runLength===0){
      const offset=header.leafDirectoryOffset+entry.offset;
      return Object.freeze({kind:"leaf",range:safeRange(offset,entry.length,header.archiveSize)});
    }
    const offset=header.tileDataOffset+entry.offset;
    return Object.freeze({kind:"tile",range:safeRange(offset,entry.length,header.archiveSize)});
  }
  function readVarint(bytes,state){
    let value=0n,shift=0n;
    while(state.offset<bytes.length&&shift<=63n){
      const b=bytes[state.offset++];
      value|=BigInt(b&127)<<shift;
      if((b&128)===0){
        if(value>BigInt(Number.MAX_SAFE_INTEGER))throw new RangeError("Directory integer exceeds safe range");
        return Number(value);
      }
      shift+=7n;
    }
    throw new Error("Malformed PMTiles directory varint");
  }
  function parseDirectory(input){
    const bytes=bytesOf(input),state={offset:0};
    const count=readVarint(bytes,state);
    if(count>1e6)throw new Error("PMTiles directory entry count exceeds limit");
    const ids=Array.from({length:count},()=>readVarint(bytes,state));
    const runs=Array.from({length:count},()=>readVarint(bytes,state));
    const lengths=Array.from({length:count},()=>readVarint(bytes,state));
    const offsets=[];
    let last=0;
    for(let i=0;i<count;i++){
      const encoded=readVarint(bytes,state);
      const offset=encoded===0?last:encoded-1;
      offsets.push(offset);last=offset;
    }
    if(state.offset!==bytes.length)throw new Error("Trailing PMTiles directory bytes");
    const out=ids.map((tileId,i)=>{
      if(i&&tileId<=ids[i-1])throw new Error("PMTiles directory IDs must be strictly increasing");
      if(runs[i]===0&&lengths[i]===0)throw new Error("Invalid PMTiles directory entry");
      if(lengths[i]<=0)throw new Error("PMTiles directory entry length must be positive");
      return Object.freeze({tileId,runLength:runs[i],length:lengths[i],offset:offsets[i]});
    });
    return Object.freeze(out);
  }
  function classifyRangeResponse(response,expected){
    const h=response&&response.headers||{};
    const get=name=>{
      if(typeof h.get==="function")return h.get(name);
      const key=Object.keys(h).find(k=>k.toLowerCase()===name.toLowerCase());
      return key?h[key]:null;
    };
    const match=/^bytes\s+(\d+)-(\d+)\/(\d+)$/i.exec(get("content-range")||"");
    const etag=get("etag"),encoding=(get("content-encoding")||"identity").toLowerCase();
    const valid=response&&response.status===206&&match&&
      Number(match[1])===expected.start&&Number(match[2])===expected.end&&
      Number(match[3])===expected.total&&encoding==="identity"&&
      typeof etag==="string"&&/^"[^"\r\n]*"$/.test(etag)&&(!expected.etag||etag===expected.etag);
    return Object.freeze({ok:!!valid,etag:valid?etag:null,reason:valid?null:"range-response-validation-failed"});
  }
  function createRangeReader(options){
    const opts=options||{},fetchImpl=opts.fetch||globalThis.fetch,cryptoApi=opts.crypto||globalThis.crypto;
    if(typeof fetchImpl!=="function")throw new TypeError("Fetch implementation is required");
    async function read(url,range){
      const wanted=safeRange(range.start,range.length,range.total);
      if(!range.archiveSha256||! /^[a-f0-9]{64}$/i.test(range.archiveSha256))throw new TypeError("Archive SHA-256 identity is required");
      const response=await fetchImpl(url,{headers:{Range:`bytes=${wanted.start}-${wanted.end}`},cache:"no-store"});
      const verdict=classifyRangeResponse(response,{...wanted,etag:range.etag});
      if(!verdict.ok)throw new Error("PMTiles range response validation failed");
      if(typeof response.arrayBuffer!=="function")throw new TypeError("ArrayBuffer response is required");
      const buffer=await response.arrayBuffer(),bytes=new Uint8Array(buffer);
      if(bytes.byteLength!==wanted.length)throw new Error("PMTiles range body length mismatch");
      const key=range.archiveSha256.toLowerCase()+":"+wanted.start+":"+wanted.end;
      return Object.freeze({bytes,etag:verdict.etag,cacheKey:key,range:wanted});
    }
    return Object.freeze({read});
  }
  return Object.freeze({HEADER_BYTES,parseHeader,parseDirectory,resolveDirectoryEntry,classifyRangeResponse,createRangeReader,safeRange});
});
