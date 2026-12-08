(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.NaviOfflinePackageStore = api;
})(typeof window !== "undefined" ? window : globalThis, function () {
  "use strict";

  const DB_VERSION = 1;
  const DEFAULT_DB_NAME = "iphone-navi-offline-experiment";
  const STORES = Object.freeze({meta:"regionMeta", files:"packageFiles"});

  function requestResult(request) {
    return new Promise((resolve,reject) => {
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error || new Error("IndexedDB request failed"));
    });
  }
  function transactionDone(tx) {
    return new Promise((resolve,reject) => {
      tx.oncomplete = () => resolve();
      tx.onabort = () => reject(tx.error || new DOMException("Transaction aborted","AbortError"));
      tx.onerror = () => reject(tx.error || new Error("IndexedDB transaction failed"));
    });
  }
  function openDatabase(indexedDB,name) {
    if (!indexedDB || typeof indexedDB.open !== "function") return Promise.reject(new TypeError("IndexedDB implementation is required"));
    return new Promise((resolve,reject) => {
      const request=indexedDB.open(name || DEFAULT_DB_NAME,DB_VERSION);
      request.onupgradeneeded=()=>{
        const db=request.result;
        if(!db.objectStoreNames.contains(STORES.meta)) db.createObjectStore(STORES.meta,{keyPath:"region"});
        if(!db.objectStoreNames.contains(STORES.files)){
          const store=db.createObjectStore(STORES.files,{keyPath:["region","generation","key"]});
          store.createIndex("byRegionGeneration",["region","generation"],{unique:false});
        }
      };
      request.onsuccess=()=>resolve(request.result);
      request.onerror=()=>reject(request.error || new Error("Could not open offline package database"));
      request.onblocked=()=>reject(new Error("Offline package database upgrade is blocked"));
    });
  }
  function validateManifest(manifest) {
    if(!manifest || typeof manifest.region!=="string" || !manifest.region ||
       typeof manifest.version!=="string" || !manifest.version ||
       !Array.isArray(manifest.files) || manifest.files.length===0) throw new TypeError("A validated package manifest is required");
    const seen=new Set();
    for(const file of manifest.files){
      if(!file || typeof file.key!=="string" || !file.key || seen.has(file.key) ||
         !Number.isSafeInteger(file.size) || file.size<0 ||
         typeof file.sha256!=="string" || !/^[a-f0-9]{64}$/i.test(file.sha256)) throw new TypeError("Invalid manifest member");
      seen.add(file.key);
    }
    return [...seen];
  }
  function bytesOf(value) {
    if(typeof Blob!=="undefined" && value instanceof Blob) return value.arrayBuffer().then(buffer=>new Uint8Array(buffer));
    if(value instanceof ArrayBuffer) return Promise.resolve(new Uint8Array(value));
    if(ArrayBuffer.isView(value)) return Promise.resolve(new Uint8Array(value.buffer,value.byteOffset,value.byteLength));
    return Promise.reject(new TypeError("Package member must be Blob, ArrayBuffer, or a typed array"));
  }

  function createRepository(options) {
    const opts=options || {};
    const indexedDB=opts.indexedDB || globalThis.indexedDB;
    const cryptoApi=opts.crypto || globalThis.crypto;
    const dbName=opts.dbName || DEFAULT_DB_NAME;
    const fault=typeof opts.fault==="function"?opts.fault:()=>{};
    let dbPromise;
    function db(){if(!dbPromise) dbPromise=openDatabase(indexedDB,dbName);return dbPromise;}
    async function readActive(region){
      const database=await db(),tx=database.transaction(STORES.meta,"readonly"),done=transactionDone(tx);
      const value=await requestResult(tx.objectStore(STORES.meta).get(region));await done;return value || null;
    }
    async function listGeneration(region,generation){
      const database=await db(),tx=database.transaction(STORES.files,"readonly"),done=transactionDone(tx);
      const values=await requestResult(tx.objectStore(STORES.files).index("byRegionGeneration").getAll([region,generation]));
      await done;return values;
    }
    async function readMember(region,generation,key){
      const database=await db(),tx=database.transaction(STORES.files,"readonly"),done=transactionDone(tx);
      const value=await requestResult(tx.objectStore(STORES.files).get([region,generation,key]));
      await done;return value || null;
    }
    async function putMember(region,generation,file,payload){
      fault("before-write",{region,generation,key:file.key});
      const bytes=await bytesOf(payload),database=await db(),tx=database.transaction(STORES.files,"readwrite");
      tx.objectStore(STORES.files).put({region,generation,key:file.key,bytes:bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),size:file.size,sha256:file.sha256.toLowerCase(),verified:false});
      await transactionDone(tx);
      fault("after-write",{region,generation,key:file.key});
    }
    async function verifyGeneration(manifest,generation){
      if(!cryptoApi || !cryptoApi.subtle) throw new Error("Web Crypto SHA-256 is unavailable");
      const invalidKeys=[],verifiedKeys=[];
      for(const file of manifest.files){
        const record=await readMember(manifest.region,generation,file.key);
        if(!record || !record.bytes || record.size!==file.size || record.bytes.byteLength!==file.size){invalidKeys.push(file.key);continue;}
        const hash=await cryptoApi.subtle.digest("SHA-256",record.bytes);
        const actual=Array.from(new Uint8Array(hash),b=>b.toString(16).padStart(2,"0")).join("");
        if(actual!==file.sha256.toLowerCase()) invalidKeys.push(file.key); else verifiedKeys.push(file.key);
      }
      return {ok:invalidKeys.length===0,invalidKeys,verifiedKeys};
    }
    async function commitGeneration(manifest,generation,expectedActive){
      fault("before-commit",{region:manifest.region,generation});
      const database=await db(),tx=database.transaction([STORES.meta,STORES.files],"readwrite");
      const meta=tx.objectStore(STORES.meta),files=tx.objectStore(STORES.files);
      const currentRequest=meta.get(manifest.region);
      currentRequest.onsuccess=()=>{
        const current=currentRequest.result || null;
        const currentGeneration=current ? current.activeGeneration || null : null;
        if(currentGeneration!==(expectedActive || null)){try{tx.abort();}catch(_){}return;}
        const cursorRequest=files.index("byRegionGeneration").openCursor(IDBKeyRange.only([manifest.region,generation]));
        cursorRequest.onsuccess=event=>{
          const cursor=event.target.result;
          if(cursor){const value=cursor.value;value.verified=true;cursor.update(value);cursor.continue();}
        };
        meta.put({region:manifest.region,activeGeneration:generation,version:manifest.version,schemaVersion:1,fileCount:manifest.files.length,committedAt:new Date().toISOString()});
      };
      try{await transactionDone(tx);}catch(error){
        const latest=await readActive(manifest.region);
        if(((latest && latest.activeGeneration) || null)!==(expectedActive || null)){
          const conflict=new Error("Active generation changed; stale commit rejected");conflict.code="STALE_GENERATION";throw conflict;
        }
        throw error;
      }
      fault("after-commit",{region:manifest.region,generation});
      return readActive(manifest.region);
    }
    async function stageAndCommit(manifest,generation,downloadMember,options2){
      validateManifest(manifest);
      if(typeof generation!=="string" || !generation) throw new TypeError("A unique generation ID is required");
      if(typeof downloadMember!=="function") throw new TypeError("downloadMember callback is required");
      const settings=options2 || {},active=await readActive(manifest.region);
      const previous=active ? active.activeGeneration || null : null;
      const expected=Object.prototype.hasOwnProperty.call(settings,"expectedActiveGeneration")?settings.expectedActiveGeneration:previous;
      if(expected!==previous){const conflict=new Error("Active generation changed before staging");conflict.code="STALE_GENERATION";throw conflict;}
      try{
        for(const file of manifest.files){
          if(settings.signal && settings.signal.aborted) throw new DOMException("Download aborted","AbortError");
          const payload=await downloadMember(file,{signal:settings.signal});
          await putMember(manifest.region,generation,file,payload);
        }
        const verification=await verifyGeneration(manifest,generation);
        if(!verification.ok){const error=new Error("Staged generation failed integrity verification: "+verification.invalidKeys.join(","));error.code="INTEGRITY_FAILED";throw error;}
        return await commitGeneration(manifest,generation,expected);
      }catch(error){
        const normalized=error && error.name==="QuotaExceededError"?{code:"QUOTA_EXCEEDED"}:
          error && error.name==="AbortError"?{code:"ABORTED"}:{code:error.code || "STAGING_FAILED"};
        const current=await readActive(manifest.region);
        const result=error instanceof Error?error:new Error(String(error));
        result.recovery=normalized;
        result.activeGenerationPreserved=((current && current.activeGeneration) || null)===previous;
        throw result;
      }
    }
    async function repair(manifest,newGeneration,downloadMember,options2){
      validateManifest(manifest);
      const active=await readActive(manifest.region);
      if(!active || !active.activeGeneration) throw new Error("No active generation to repair");
      const oldGeneration=active.activeGeneration;
      const verification=await verifyGeneration(manifest,oldGeneration);
      const invalid=new Set(verification.invalidKeys);
      return stageAndCommit(manifest,newGeneration,async(file,ctx)=>{
        if(invalid.has(file.key)) return downloadMember(file,ctx);
        const existing=await readMember(manifest.region,oldGeneration,file.key);
        if(!existing) throw new Error("Verified source member disappeared: "+file.key);
        return existing.bytes;
      },Object.assign({},options2 || {},{expectedActiveGeneration:oldGeneration}));
    }
    async function removeStaging(region,generation){
      const active=await readActive(region);
      if(active && active.activeGeneration===generation) throw new Error("Refusing to remove active package generation");
      const database=await db(),tx=database.transaction(STORES.files,"readwrite"),store=tx.objectStore(STORES.files);
      const range=IDBKeyRange.only([region,generation]);
      await new Promise((resolve,reject)=>{
        const request=store.index("byRegionGeneration").openKeyCursor(range);
        request.onerror=()=>reject(request.error || new Error("Could not enumerate staging generation"));
        request.onsuccess=()=>{
          const cursor=request.result;
          if(!cursor)return resolve();
          store.delete(cursor.primaryKey);cursor.continue();
        };
      });
      await transactionDone(tx);
    }
    async function getStatus(region){
      const value=await readActive(region);
      return value?{region,installed:true,activeGeneration:value.activeGeneration,version:value.version,fileCount:value.fileCount}:{region,installed:false,activeGeneration:null};
    }
    async function close(){if(dbPromise){(await dbPromise).close();dbPromise=null;}}
    return Object.freeze({readActive,listGeneration,readMember,verifyGeneration,stageAndCommit,repair,removeStaging,getStatus,close});
  }
  return Object.freeze({createRepository,openDatabase,DB_VERSION,DEFAULT_DB_NAME});
});
