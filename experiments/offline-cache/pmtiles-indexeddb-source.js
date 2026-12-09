(function(root,factory){
  const api=factory();
  if(typeof module==="object"&&module.exports)module.exports=api;
  if(root)root.NaviPMTilesIndexedDBSource=api;
})(typeof window!=="undefined"?window:globalThis,function(){
  "use strict";

  const STORE_NAME="ranges";

  function assertRange(offset,length){
    if(!Number.isSafeInteger(offset)||!Number.isSafeInteger(length)||offset<0||length<=0||
       !Number.isSafeInteger(offset+length))throw new RangeError("Invalid PMTiles byte range");
  }
  function asArrayBuffer(value){
    if(value instanceof ArrayBuffer)return value.slice(0);
    if(ArrayBuffer.isView(value)){
      return value.buffer.slice(value.byteOffset,value.byteOffset+value.byteLength);
    }
    throw new TypeError("PMTiles Source data must be an ArrayBuffer or typed array");
  }
  function makeError(message,code){
    const error=new Error(message);
    error.code=code;
    return error;
  }
  function openDatabase(indexedDB,dbName){
    return new Promise((resolve,reject)=>{
      const request=indexedDB.open(dbName,1);
      request.onupgradeneeded=()=>{
        const db=request.result;
        if(!db.objectStoreNames.contains(STORE_NAME)){
          db.createObjectStore(STORE_NAME,{keyPath:"id"});
        }
      };
      request.onsuccess=()=>resolve(request.result);
      request.onerror=()=>reject(request.error||new Error("IndexedDB open failed"));
      request.onblocked=()=>reject(makeError("IndexedDB upgrade blocked","IDB_BLOCKED"));
    });
  }
  function readRecord(db,id){
    return new Promise((resolve,reject)=>{
      const tx=db.transaction(STORE_NAME,"readonly");
      const request=tx.objectStore(STORE_NAME).get(id);
      let value;
      request.onsuccess=()=>{value=request.result;};
      request.onerror=()=>reject(request.error||new Error("IndexedDB range read failed"));
      tx.oncomplete=()=>resolve(value||null);
      tx.onabort=()=>reject(tx.error||new Error("IndexedDB range read aborted"));
      tx.onerror=()=>reject(tx.error||new Error("IndexedDB range read failed"));
    });
  }
  function writeRecord(db,record){
    return new Promise((resolve,reject)=>{
      const tx=db.transaction(STORE_NAME,"readwrite");
      tx.objectStore(STORE_NAME).put(record);
      tx.oncomplete=()=>resolve();
      tx.onabort=()=>reject(tx.error||new Error("IndexedDB range write aborted"));
      tx.onerror=()=>reject(tx.error||new Error("IndexedDB range write failed"));
    });
  }

  function createIndexedDBRangeSource(options){
    const opts=options||{};
    const idb=opts.indexedDB||(typeof indexedDB!=="undefined"?indexedDB:null);
    const archiveKey=opts.archiveKey;
    const protocolKey=opts.protocolKey==null?"pmtiles-idb:"+archiveKey:opts.protocolKey;
    const dbName=opts.dbName||"iphone-navi-pmtiles-ranges-experiment";
    const onlineSource=opts.onlineSource||null;
    if(!idb||typeof idb.open!=="function")throw new TypeError("IndexedDB implementation is required");
    if(typeof archiveKey!=="string"||archiveKey.length<8)throw new TypeError("Stable archive identity is required");
    if(typeof protocolKey!=="string"||protocolKey.length===0)throw new TypeError("PMTiles Protocol key is required");
    if(onlineSource&&typeof onlineSource.getBytes!=="function")throw new TypeError("Online source must implement getBytes");

    let dbPromise=null,closed=false;
    const counters={requests:0,idbHits:0,onlineMisses:0,bytesFromIDB:0,bytesFromOnline:0};
    function db(){
      if(closed)throw makeError("Range source is closed","IDB_SOURCE_CLOSED");
      if(!dbPromise)dbPromise=openDatabase(idb,dbName);
      return dbPromise;
    }
    async function getBytes(offset,length,signal,etag){
      assertRange(offset,length);
      if(signal&&signal.aborted)throw signal.reason||makeError("Range read aborted","ABORTED");
      counters.requests++;
      const rangeId=archiveKey+":"+offset+":"+length;
      const connection=await db();
      const cached=await readRecord(connection,rangeId);
      if(cached){
        const data=asArrayBuffer(cached.data);
        if(data.byteLength===length&&cached.archiveKey===archiveKey&&
           (etag==null?true:(cached.etag!=null&&cached.etag===etag))){
          counters.idbHits++;
          counters.bytesFromIDB+=data.byteLength;
          return {data,etag:cached.etag||undefined,expires:cached.expires,cacheControl:cached.cacheControl};
        }
      }
      counters.onlineMisses++;
      if(!onlineSource)throw makeError("Requested PMTiles range is not available offline","OFFLINE_RANGE_MISS");
      const response=await onlineSource.getBytes(offset,length,signal,etag);
      if(signal&&signal.aborted)throw signal.reason||makeError("Range read aborted","ABORTED");
      if(!response||response.data==null)throw new TypeError("Online PMTiles Source returned no data");
      const data=asArrayBuffer(response.data);
      if(data.byteLength!==length)throw makeError("Online PMTiles range length mismatch","RANGE_LENGTH_MISMATCH");
      if(etag&&response.etag&&etag!==response.etag)throw makeError("PMTiles ETag changed during range read","ETAG_MISMATCH");
      const record={
        id:rangeId,archiveKey,offset,length,data:data.slice(0),
        etag:response.etag||etag||null,
        expires:response.expires||null,
        cacheControl:response.cacheControl||null,
        savedAt:Date.now()
      };
      await writeRecord(connection,record);
      counters.bytesFromOnline+=data.byteLength;
      return {data,etag:record.etag||undefined,expires:record.expires||undefined,cacheControl:record.cacheControl||undefined};
    }
    return Object.freeze({
      getKey:()=>protocolKey,
      getBytes,
      stats:()=>Object.freeze({...counters}),
      close:async()=>{closed=true;if(dbPromise){const connection=await dbPromise;connection.close();}}
    });
  }

  return Object.freeze({createIndexedDBRangeSource});
});
