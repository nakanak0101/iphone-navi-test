(function(root,factory){
  const api=factory();
  if(typeof module==="object"&&module.exports)module.exports=api;
  if(root)root.NaviOfflinePackageStore=api;
})(typeof window!=="undefined"?window:globalThis,function(){
  "use strict";

  const DB_VERSION=3;
  const DEFAULT_DB_NAME="iphone-navi-offline-experiment";
  const STORES=Object.freeze({
    meta:"regionMeta",
    files:"packageFiles",
    locks:"regionLocks",
    generations:"packageGenerations",
    transferStates:"downloadStates",
    transferChunks:"downloadChunks"
  });

  function requestResult(request){
    return new Promise((resolve,reject)=>{
      request.onsuccess=()=>resolve(request.result);
      request.onerror=()=>reject(request.error||new Error("IndexedDB request failed"));
    });
  }
  function transactionDone(tx){
    return new Promise((resolve,reject)=>{
      tx.oncomplete=()=>resolve();
      tx.onabort=()=>reject(tx.error||new DOMException("Transaction aborted","AbortError"));
      tx.onerror=()=>reject(tx.error||new Error("IndexedDB transaction failed"));
    });
  }
  function openDatabase(indexedDB,name){
    if(!indexedDB||typeof indexedDB.open!=="function")return Promise.reject(new TypeError("IndexedDB implementation is required"));
    return new Promise((resolve,reject)=>{
      const request=indexedDB.open(name||DEFAULT_DB_NAME,DB_VERSION);
      request.onupgradeneeded=()=>{
        const db=request.result;
        if(!db.objectStoreNames.contains(STORES.meta))db.createObjectStore(STORES.meta,{keyPath:"region"});
        if(!db.objectStoreNames.contains(STORES.files)){
          const store=db.createObjectStore(STORES.files,{keyPath:["region","generation","key"]});
          store.createIndex("byRegionGeneration",["region","generation"],{unique:false});
        }
        if(!db.objectStoreNames.contains(STORES.locks))db.createObjectStore(STORES.locks,{keyPath:"region"});
        if(!db.objectStoreNames.contains(STORES.generations)){
          const store=db.createObjectStore(STORES.generations,{keyPath:["region","generation"]});
          store.createIndex("byRegion","region",{unique:false});
        }
        if(!db.objectStoreNames.contains(STORES.transferStates)){
          const store=db.createObjectStore(STORES.transferStates,{keyPath:["region","generation","key"]});
          store.createIndex("byRegionGeneration",["region","generation"],{unique:false});
          store.createIndex("byTransfer",["region","generation","key"],{unique:true});
        }
        if(!db.objectStoreNames.contains(STORES.transferChunks)){
          const store=db.createObjectStore(STORES.transferChunks,{keyPath:["region","generation","key","offset"]});
          store.createIndex("byRegionGeneration",["region","generation"],{unique:false});
          store.createIndex("byTransfer",["region","generation","key"],{unique:false});
        }
      };
      request.onsuccess=()=>{
        const database=request.result;
        database.onversionchange=()=>database.close();
        resolve(database);
      };
      request.onerror=()=>reject(request.error||new Error("Could not open offline package database"));
      request.onblocked=()=>reject(new Error("Offline package database upgrade is blocked"));
    });
  }
  function validateManifest(manifest){
    if(!manifest||typeof manifest.region!=="string"||!manifest.region||
       typeof manifest.version!=="string"||!manifest.version||
       !Array.isArray(manifest.files)||manifest.files.length===0)throw new TypeError("A validated package manifest is required");
    const seen=new Set();
    for(const file of manifest.files){
      if(!file||typeof file.key!=="string"||!file.key||seen.has(file.key)||
         !Number.isSafeInteger(file.size)||file.size<0||
         typeof file.sha256!=="string"||!/^[a-f0-9]{64}$/i.test(file.sha256))throw new TypeError("Invalid manifest member");
      seen.add(file.key);
    }
    return [...seen];
  }
  function bytesOf(value){
    if(typeof Blob!=="undefined"&&value instanceof Blob)return value.arrayBuffer().then(buffer=>new Uint8Array(buffer));
    if(value instanceof ArrayBuffer)return Promise.resolve(new Uint8Array(value));
    if(ArrayBuffer.isView(value))return Promise.resolve(new Uint8Array(value.buffer,value.byteOffset,value.byteLength));
    return Promise.reject(new TypeError("Package member must be Blob, ArrayBuffer, or a typed array"));
  }
  function isStrongETag(value){return typeof value==="string"&&/^"[^"\r\n]*"$/.test(value);}
  function digestHex(buffer){
    return Array.from(new Uint8Array(buffer),b=>b.toString(16).padStart(2,"0")).join("");
  }

  function createRepository(options){
    const opts=options||{};
    const indexedDB=opts.indexedDB||globalThis.indexedDB;
    const cryptoApi=opts.crypto||globalThis.crypto;
    const keyRange=opts.IDBKeyRange||globalThis.IDBKeyRange;
    const dbName=opts.dbName||DEFAULT_DB_NAME;
    const fault=typeof opts.fault==="function"?opts.fault:()=>{};
    const now=typeof opts.now==="function"?opts.now:()=>Date.now();
    const ownerId=opts.ownerId||(typeof crypto!=="undefined"&&crypto.randomUUID?crypto.randomUUID():"owner-"+Math.random().toString(36).slice(2));
    const leaseMs=Number.isSafeInteger(opts.leaseMs)&&opts.leaseMs>=3000?opts.leaseMs:120000;
    let dbPromise;

    function db(){if(!dbPromise)dbPromise=openDatabase(indexedDB,dbName);return dbPromise;}
    function onlyRange(value){
      if(!keyRange||typeof keyRange.only!=="function")throw new Error("IDBKeyRange.only is unavailable; inject it in test environments");
      return keyRange.only(value);
    }
    async function readActive(region){
      const database=await db(),tx=database.transaction(STORES.meta,"readonly"),done=transactionDone(tx);
      const value=await requestResult(tx.objectStore(STORES.meta).get(region));await done;return value||null;
    }
    async function readLock(region){
      const database=await db(),tx=database.transaction(STORES.locks,"readonly"),done=transactionDone(tx);
      const value=await requestResult(tx.objectStore(STORES.locks).get(region));await done;return value||null;
    }
    async function readGeneration(region,generation){
      const database=await db(),tx=database.transaction(STORES.generations,"readonly"),done=transactionDone(tx);
      const value=await requestResult(tx.objectStore(STORES.generations).get([region,generation]));await done;return value||null;
    }
    async function acquireLease(manifest,generation,expectedActive){
      const region=manifest.region;
      const database=await db(),tx=database.transaction([STORES.meta,STORES.locks,STORES.generations],"readwrite");
      const meta=tx.objectStore(STORES.meta),locks=tx.objectStore(STORES.locks),generations=tx.objectStore(STORES.generations);
      const metaReq=meta.get(region),lockReq=locks.get(region),generationReq=generations.get([region,generation]);
      let failure=null,checked=0;
      function check(){
        checked++;if(checked!==3)return;
        const current=metaReq.result||null;
        const active=(current&&current.activeGeneration)||null;
        if(active!==(expectedActive||null)){
          failure=new Error("Active generation changed before acquiring lease");failure.code="STALE_GENERATION";tx.abort();return;
        }
        const lock=lockReq.result||null;
        if(lock&&lock.expiresAt>now()){
          failure=new Error("Region update is already active");failure.code="REGION_BUSY";tx.abort();return;
        }
        const existing=generationReq.result||null;
        if(existing&&(existing.status!=="staging"||existing.version!==manifest.version||
           (existing.expectedActive||null)!==(expectedActive||null))){
          failure=new Error("Generation ID already belongs to a different or committed package");failure.code="GENERATION_EXISTS";tx.abort();return;
        }
        const timestamp=now();
        generations.put({
          region,generation,version:manifest.version,
          status:"staging",
          expectedActive:expectedActive||null,
          createdAt:existing?existing.createdAt:timestamp,
          lastTouchedAt:timestamp,
          fileCount:manifest.files.length
        });
        locks.put({region,ownerId,generation,expectedActive:expectedActive||null,expiresAt:timestamp+leaseMs,updatedAt:timestamp});
      }
      metaReq.onsuccess=check;lockReq.onsuccess=check;generationReq.onsuccess=check;
      try{await transactionDone(tx);}catch(error){throw failure||error;}
      return {region,ownerId,generation,expectedActive:expectedActive||null};
    }
    async function renewLease(lease){
      const database=await db(),tx=database.transaction([STORES.locks,STORES.generations],"readwrite");
      const locks=tx.objectStore(STORES.locks),generations=tx.objectStore(STORES.generations);
      const lockReq=locks.get(lease.region),generationReq=generations.get([lease.region,lease.generation]);
      let failure=null,checked=0;
      function check(){
        checked++;if(checked!==2)return;
        const lock=lockReq.result||null,record=generationReq.result||null;
        if(!lock||lock.ownerId!==lease.ownerId||lock.generation!==lease.generation||lock.expiresAt<=now()||
           !record||record.status!=="staging"){
          failure=new Error("Region update lease was lost or expired");failure.code="LEASE_LOST";tx.abort();return;
        }
        const timestamp=now();lock.expiresAt=timestamp+leaseMs;lock.updatedAt=timestamp;
        record.lastTouchedAt=timestamp;
        locks.put(lock);generations.put(record);
      }
      lockReq.onsuccess=check;generationReq.onsuccess=check;
      try{await transactionDone(tx);}catch(error){throw failure||error;}
    }
    async function releaseLease(lease){
      const database=await db(),tx=database.transaction(STORES.locks,"readwrite"),store=tx.objectStore(STORES.locks),request=store.get(lease.region);
      request.onsuccess=()=>{const current=request.result;if(current&&current.ownerId===lease.ownerId&&current.generation===lease.generation)store.delete(lease.region);};
      await transactionDone(tx);
    }
    async function listGeneration(region,generation){
      const database=await db(),tx=database.transaction(STORES.files,"readonly"),done=transactionDone(tx);
      const values=await requestResult(tx.objectStore(STORES.files).index("byRegionGeneration").getAll([region,generation]));
      await done;return values;
    }
    async function readMember(region,generation,key){
      const database=await db(),tx=database.transaction(STORES.files,"readonly"),done=transactionDone(tx);
      const value=await requestResult(tx.objectStore(STORES.files).get([region,generation,key]));
      await done;return value||null;
    }
    async function putMember(region,generation,file,payload,lease){
      fault("before-write",{region,generation,key:file.key});
      const bytes=await bytesOf(payload);
      const database=await db(),tx=database.transaction([STORES.files,STORES.locks,STORES.generations],"readwrite");
      const files=tx.objectStore(STORES.files),locks=tx.objectStore(STORES.locks),generations=tx.objectStore(STORES.generations);
      const lockReq=locks.get(region),generationReq=generations.get([region,generation]);
      let failure=null,checked=0;
      function check(){
        checked++;if(checked!==2)return;
        const lock=lockReq.result||null,record=generationReq.result||null;
        if(!lease||!lock||lock.ownerId!==lease.ownerId||lock.generation!==generation||lock.expiresAt<=now()||
           !record||record.status!=="staging"){
          failure=new Error("Cannot write package member without a live staging lease");failure.code="LEASE_LOST";tx.abort();return;
        }
        const timestamp=now();
        lock.expiresAt=timestamp+leaseMs;lock.updatedAt=timestamp;record.lastTouchedAt=timestamp;
        locks.put(lock);generations.put(record);
        files.put({
          region,generation,key:file.key,
          bytes:bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),
          size:file.size,sha256:file.sha256.toLowerCase(),verified:false,
          updatedAt:timestamp
        });
      }
      lockReq.onsuccess=check;generationReq.onsuccess=check;
      try{await transactionDone(tx);}catch(error){throw failure||error;}
      fault("after-write",{region,generation,key:file.key});
    }
    async function isMemberValid(manifest,generation,file){
      if(!cryptoApi||!cryptoApi.subtle)throw new Error("Web Crypto SHA-256 is unavailable");
      const record=await readMember(manifest.region,generation,file.key);
      if(!record||!record.bytes||record.size!==file.size||record.bytes.byteLength!==file.size)return false;
      const hash=await cryptoApi.subtle.digest("SHA-256",record.bytes);
      return digestHex(hash)===file.sha256.toLowerCase();
    }
    async function verifyGeneration(manifest,generation){
      const invalidKeys=[],verifiedKeys=[];
      for(const file of manifest.files){
        if(await isMemberValid(manifest,generation,file))verifiedKeys.push(file.key);
        else invalidKeys.push(file.key);
      }
      return {ok:invalidKeys.length===0,invalidKeys,verifiedKeys};
    }

    async function getTransfer(region,generation,key){
      const database=await db(),tx=database.transaction([STORES.transferStates,STORES.transferChunks],"readonly");
      const done=transactionDone(tx);
      const stateRequest=tx.objectStore(STORES.transferStates).get([region,generation,key]);
      const chunksRequest=tx.objectStore(STORES.transferChunks).index("byTransfer").getAll([region,generation,key]);
      const [state,chunks]=await Promise.all([requestResult(stateRequest),requestResult(chunksRequest)]);
      await done;
      chunks.sort((a,b)=>a.offset-b.offset);
      return {state:state||null,chunks};
    }
    async function readTransfer(region,generation,key){
      const transfer=await getTransfer(region,generation,key);
      if(!transfer.state)throw new Error("No persistent transfer state exists");
      let expectedOffset=0;
      for(const chunk of transfer.chunks){
        if(chunk.offset!==expectedOffset||!(chunk.bytes instanceof ArrayBuffer))throw new Error("Persistent transfer chunks are not contiguous");
        expectedOffset+=chunk.bytes.byteLength;
      }
      if(expectedOffset!==transfer.state.offset)throw new Error("Persistent transfer offset does not match stored chunks");
      if(typeof Blob!=="undefined")return new Blob(transfer.chunks.map(chunk=>chunk.bytes));
      const output=new Uint8Array(expectedOffset);let offset=0;
      for(const chunk of transfer.chunks){const bytes=new Uint8Array(chunk.bytes);output.set(bytes,offset);offset+=bytes.byteLength;}
      return output;
    }
    async function appendTransferChunk(region,generation,file,offset,etag,payload){
      if(!isStrongETag(etag))throw new TypeError("A strong ETag is required for resumable storage");
      if(!Number.isSafeInteger(offset)||offset<0)throw new TypeError("A valid transfer offset is required");
      const bytes=await bytesOf(payload);
      if(bytes.byteLength===0)throw new TypeError("Empty transfer chunks are not stored");
      const database=await db(),tx=database.transaction([STORES.locks,STORES.generations,STORES.transferStates,STORES.transferChunks],"readwrite");
      const locks=tx.objectStore(STORES.locks),generations=tx.objectStore(STORES.generations);
      const states=tx.objectStore(STORES.transferStates),chunks=tx.objectStore(STORES.transferChunks);
      const lockReq=locks.get(region),generationReq=generations.get([region,generation]),stateReq=states.get([region,generation,file.key]);
      let failure=null,checked=0;
      function check(){
        checked++;if(checked!==3)return;
        const lock=lockReq.result||null,record=generationReq.result||null,state=stateReq.result||null;
        if(!lock||lock.ownerId!==ownerId||lock.generation!==generation||lock.expiresAt<=now()||
           !record||record.status!=="staging"){
          failure=new Error("Cannot checkpoint transfer without a live staging lease");failure.code="LEASE_LOST";tx.abort();return;
        }
        const currentOffset=state?state.offset:0;
        if(currentOffset!==offset){
          failure=new Error("Transfer offset changed; stale chunk rejected");failure.code="TRANSFER_OFFSET_MISMATCH";tx.abort();return;
        }
        if(state&&(state.etag!==etag||state.expectedSize!==file.size||state.sha256!==file.sha256.toLowerCase())){
          failure=new Error("Transfer validator or manifest changed");failure.code="TRANSFER_VALIDATOR_MISMATCH";tx.abort();return;
        }
        if(!state&&offset!==0){
          failure=new Error("Cannot resume without a persisted starting chunk");failure.code="TRANSFER_STATE_MISSING";tx.abort();return;
        }
        const timestamp=now();
        chunks.put({
          region,generation,key:file.key,offset,
          bytes:bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),
          byteLength:bytes.byteLength,createdAt:timestamp
        });
        states.put({
          region,generation,key:file.key,
          offset:offset+bytes.byteLength,etag,expectedSize:file.size,
          sha256:file.sha256.toLowerCase(),updatedAt:timestamp
        });
        record.lastTouchedAt=timestamp;
        lock.expiresAt=timestamp+leaseMs;lock.updatedAt=timestamp;
        generations.put(record);locks.put(lock);
      }
      lockReq.onsuccess=check;generationReq.onsuccess=check;stateReq.onsuccess=check;
      try{await transactionDone(tx);}catch(error){throw failure||error;}
      return {offset:offset+bytes.byteLength,etag};
    }
    async function clearTransfer(region,generation,key){
      const database=await db(),tx=database.transaction([STORES.transferStates,STORES.transferChunks],"readwrite");
      const states=tx.objectStore(STORES.transferStates),chunks=tx.objectStore(STORES.transferChunks);
      states.delete([region,generation,key]);
      const request=chunks.index("byTransfer").openKeyCursor(onlyRange([region,generation,key]));
      request.onerror=()=>{try{tx.abort();}catch(_){}};
      request.onsuccess=()=>{
        const cursor=request.result;
        if(cursor){chunks.delete(cursor.primaryKey);cursor.continue();}
      };
      await transactionDone(tx);
    }

    function deleteGenerationRecords(tx,region,generation){
      const targets=[
        [STORES.files,"byRegionGeneration",[region,generation]],
        [STORES.transferStates,"byRegionGeneration",[region,generation]],
        [STORES.transferChunks,"byRegionGeneration",[region,generation]]
      ];
      for(const [storeName,indexName,key] of targets){
        const store=tx.objectStore(storeName),request=store.index(indexName).openKeyCursor(onlyRange(key));
        request.onerror=()=>{try{tx.abort();}catch(_){}};
        request.onsuccess=()=>{
          const cursor=request.result;
          if(cursor){store.delete(cursor.primaryKey);cursor.continue();}
        };
      }
    }
    async function removeStaging(region,generation){
      const database=await db(),tx=database.transaction(
        [STORES.meta,STORES.locks,STORES.generations,STORES.files,STORES.transferStates,STORES.transferChunks],"readwrite");
      const meta=tx.objectStore(STORES.meta),locks=tx.objectStore(STORES.locks),generations=tx.objectStore(STORES.generations);
      const metaReq=meta.get(region),lockReq=locks.get(region);let failure=null,checked=0;
      function check(){
        checked++;if(checked!==2)return;
        const active=metaReq.result||null,lock=lockReq.result||null;
        if(active&&active.activeGeneration===generation){
          failure=new Error("Refusing to remove active package generation");tx.abort();return;
        }
        if(lock&&lock.generation===generation&&lock.expiresAt>now()){
          failure=new Error("Refusing to remove a generation with an active lease");tx.abort();return;
        }
        generations.delete([region,generation]);
        if(lock&&lock.generation===generation&&lock.expiresAt<=now())locks.delete(region);
        deleteGenerationRecords(tx,region,generation);
      }
      metaReq.onsuccess=check;lockReq.onsuccess=check;
      try{await transactionDone(tx);}catch(error){throw failure||error;}
    }
    async function cleanupAbandonedStaging(options2){
      const settings=options2||{};
      const olderThanMs=Number.isSafeInteger(settings.olderThanMs)&&settings.olderThanMs>=0?settings.olderThanMs:24*60*60*1000;
      const limit=Number.isSafeInteger(settings.limit)&&settings.limit>0?settings.limit:100;
      const cutoff=now()-olderThanMs;
      const database=await db(),tx=database.transaction(
        [STORES.meta,STORES.locks,STORES.generations,STORES.files,STORES.transferStates,STORES.transferChunks],"readwrite");
      const metas=tx.objectStore(STORES.meta),locks=tx.objectStore(STORES.locks),generations=tx.objectStore(STORES.generations);
      const removed=[];
      const request=generations.openCursor();
      request.onerror=()=>{try{tx.abort();}catch(_){}};
      request.onsuccess=event=>{
        const cursor=event.target.result;
        if(!cursor)return;
        const record=cursor.value;
        if(removed.length>=limit||record.status!=="staging"||record.lastTouchedAt>cutoff){
          cursor.continue();return;
        }
        const metaReq=metas.get(record.region),lockReq=locks.get(record.region);
        let checked=0;
        function check(){
          checked++;if(checked!==2)return;
          const active=metaReq.result||null,lock=lockReq.result||null;
          const isActive=!!(active&&active.activeGeneration===record.generation);
          const hasLiveLease=!!(lock&&lock.generation===record.generation&&lock.expiresAt>now());
          if(isActive||hasLiveLease){cursor.continue();return;}
          cursor.delete();
          if(lock&&lock.generation===record.generation&&lock.expiresAt<=now())locks.delete(record.region);
          deleteGenerationRecords(tx,record.region,record.generation);
          removed.push({region:record.region,generation:record.generation});
          cursor.continue();
        }
        metaReq.onsuccess=check;lockReq.onsuccess=check;
      };
      await transactionDone(tx);
      return {removed,count:removed.length,cutoff};
    }

    async function commitGeneration(manifest,generation,expectedActive,lease){
      fault("before-commit",{region:manifest.region,generation});
      const database=await db(),tx=database.transaction(
        [STORES.meta,STORES.files,STORES.locks,STORES.generations],"readwrite");
      const meta=tx.objectStore(STORES.meta),files=tx.objectStore(STORES.files);
      const locks=tx.objectStore(STORES.locks),generations=tx.objectStore(STORES.generations);
      const currentReq=meta.get(manifest.region),lockReq=locks.get(manifest.region);
      const nextReq=generations.get([manifest.region,generation]);
      let failure=null,checked=0;
      function check(){
        checked++;if(checked!==3)return;
        const current=currentReq.result||null,lock=lockReq.result||null,next=nextReq.result||null;
        const currentGeneration=(current&&current.activeGeneration)||null;
        if(currentGeneration!==(expectedActive||null)){
          failure=new Error("Active generation changed; stale commit rejected");failure.code="STALE_GENERATION";tx.abort();return;
        }
        if(!lock||lock.ownerId!==lease.ownerId||lock.generation!==generation||lock.expiresAt<=now()||
           !next||next.status!=="staging"||next.version!==manifest.version){
          failure=new Error("Region update lease or staging generation was lost");failure.code="LEASE_LOST";tx.abort();return;
        }
        const fileCursor=files.index("byRegionGeneration").openCursor(onlyRange([manifest.region,generation]));
        fileCursor.onsuccess=event=>{
          const cursor=event.target.result;
          if(cursor){const value=cursor.value;value.verified=true;cursor.update(value);cursor.continue();}
        };
        if(currentGeneration){
          const previousReq=generations.get([manifest.region,currentGeneration]);
          previousReq.onsuccess=()=>{
            const previous=previousReq.result;
            if(previous){previous.status="retired";previous.retiredAt=now();generations.put(previous);}
          };
        }
        next.status="active";next.activatedAt=now();next.lastTouchedAt=now();next.fileCount=manifest.files.length;
        generations.put(next);
        meta.put({
          region:manifest.region,activeGeneration:generation,version:manifest.version,
          schemaVersion:DB_VERSION,fileCount:manifest.files.length,committedAt:new Date().toISOString()
        });
        locks.delete(manifest.region);
      }
      currentReq.onsuccess=check;lockReq.onsuccess=check;nextReq.onsuccess=check;
      try{await transactionDone(tx);}catch(error){throw failure||error;}
      fault("after-commit",{region:manifest.region,generation});
      return readActive(manifest.region);
    }
    async function stageAndCommit(manifest,generation,downloadMember,options2){
      validateManifest(manifest);
      if(typeof generation!=="string"||!generation)throw new TypeError("A unique generation ID is required");
      if(typeof downloadMember!=="function")throw new TypeError("downloadMember callback is required");
      const settings=options2||{},active=await readActive(manifest.region);
      const previous=(active&&active.activeGeneration)||null;
      const expected=Object.prototype.hasOwnProperty.call(settings,"expectedActiveGeneration")?settings.expectedActiveGeneration:previous;
      if(expected!==previous){const error=new Error("Active generation changed before staging");error.code="STALE_GENERATION";throw error;}
      let lease=null;
      try{
        lease=await acquireLease(manifest,generation,expected);
        for(const file of manifest.files){
          if(settings.signal&&settings.signal.aborted)throw new DOMException("Download aborted","AbortError");
          await renewLease(lease);
          if(await isMemberValid(manifest,generation,file)){
            await clearTransfer(manifest.region,generation,file.key);
            continue;
          }
          const downloaded=await downloadMember(file,{
            signal:settings.signal,region:manifest.region,generation,
            checkpoint:()=>renewLease(lease)
          });
          const wrapped=downloaded&&downloaded.__naviDownloadResult===true;
          const payload=wrapped?downloaded.payload:downloaded;
          await putMember(manifest.region,generation,file,payload,lease);
          if(wrapped&&typeof downloaded.afterPersist==="function")await downloaded.afterPersist();
        }
        const verification=await verifyGeneration(manifest,generation);
        if(!verification.ok){
          const error=new Error("Staged generation failed integrity verification: "+verification.invalidKeys.join(","));
          error.code="INTEGRITY_FAILED";throw error;
        }
        return await commitGeneration(manifest,generation,expected,lease);
      }catch(error){
        const normalized=error&&error.name==="QuotaExceededError"?{code:"QUOTA_EXCEEDED"}:
          error&&error.name==="AbortError"?{code:"ABORTED"}:{code:error.code||"STAGING_FAILED"};
        const current=await readActive(manifest.region);
        const result=error instanceof Error?error:new Error(String(error));
        result.recovery=normalized;
        result.activeGenerationPreserved=((current&&current.activeGeneration)||null)===previous;
        throw result;
      }finally{
        if(lease){try{await releaseLease(lease);}catch(_){}}
      }
    }
    async function repair(manifest,newGeneration,downloadMember,options2){
      validateManifest(manifest);
      const active=await readActive(manifest.region);
      if(!active||!active.activeGeneration)throw new Error("No active generation to repair");
      const oldGeneration=active.activeGeneration;
      const verification=await verifyGeneration(manifest,oldGeneration);
      const invalid=new Set(verification.invalidKeys);
      return stageAndCommit(manifest,newGeneration,async(file,ctx)=>{
        if(invalid.has(file.key))return downloadMember(file,ctx);
        const existing=await readMember(manifest.region,oldGeneration,file.key);
        if(!existing)throw new Error("Verified source member disappeared: "+file.key);
        return existing.bytes;
      },Object.assign({},options2||{},{expectedActiveGeneration:oldGeneration}));
    }
    async function getStatus(region){
      const value=await readActive(region);
      return value?{region,installed:true,activeGeneration:value.activeGeneration,version:value.version,fileCount:value.fileCount}:
        {region,installed:false,activeGeneration:null};
    }
    async function close(){if(dbPromise){(await dbPromise).close();dbPromise=null;}}
    return Object.freeze({
      readActive,readLock,readGeneration,listGeneration,readMember,verifyGeneration,
      stageAndCommit,repair,removeStaging,cleanupAbandonedStaging,
      getTransfer,readTransfer,appendTransferChunk,clearTransfer,getStatus,close
    });
  }
  return Object.freeze({createRepository,openDatabase,DB_VERSION,DEFAULT_DB_NAME});
});
