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
    return new Promise((resolve, reject) => {
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error || new Error("IndexedDB request failed"));
    });
  }

  function transactionDone(tx) {
    return new Promise((resolve, reject) => {
      tx.oncomplete = () => resolve();
      tx.onabort = () => reject(tx.error || new DOMException("Transaction aborted","AbortError"));
      tx.onerror = () => reject(tx.error || new Error("IndexedDB transaction failed"));
    });
  }

  function openDatabase(indexedDB, name) {
    if (!indexedDB || typeof indexedDB.open !== "function") {
      return Promise.reject(new TypeError("IndexedDB implementation is required"));
    }
    return new Promise((resolve,reject) => {
      const request = indexedDB.open(name || DEFAULT_DB_NAME, DB_VERSION);
      request.onupgradeneeded = () => {
        const db = request.result;
        if (!db.objectStoreNames.contains(STORES.meta)) db.createObjectStore(STORES.meta,{keyPath:"region"});
        if (!db.objectStoreNames.contains(STORES.files)) {
          const store = db.createObjectStore(STORES.files,{keyPath:["region","generation","key"]});
          store.createIndex("byRegionGeneration",["region","generation"],{unique:false});
        }
      };
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error || new Error("Could not open offline package database"));
      request.onblocked = () => reject(new Error("Offline package database upgrade is blocked by another open client"));
    });
  }

  function keyList(manifest) {
    if (!manifest || typeof manifest.region !== "string" || !manifest.region ||
        typeof manifest.version !== "string" || !manifest.version ||
        !Array.isArray(manifest.files) || manifest.files.length === 0) {
      throw new TypeError("A validated package manifest is required");
    }
    const keys = new Set();
    for (const file of manifest.files) {
      if (!file || typeof file.key !== "string" || !file.key || keys.has(file.key) ||
          !Number.isSafeInteger(file.size) || file.size < 0 ||
          typeof file.sha256 !== "string" || !/^[a-f0-9]{64}$/i.test(file.sha256)) {
        throw new TypeError("Invalid manifest member");
      }
      keys.add(file.key);
    }
    return [...keys];
  }

  function bytesOf(value) {
    if (value instanceof Blob) return value.arrayBuffer().then(buffer => new Uint8Array(buffer));
    if (value instanceof ArrayBuffer) return new Uint8Array(value);
    if (ArrayBuffer.isView(value)) return new Uint8Array(value.buffer,value.byteOffset,value.byteLength);
    throw new TypeError("Package member must be Blob, ArrayBuffer, or a typed array");
  }

  function createRepository(options) {
    const opts = options || {};
    const indexedDB = opts.indexedDB || (typeof globalThis !== "undefined" ? globalThis.indexedDB : null);
    const cryptoApi = opts.crypto || (typeof globalThis !== "undefined" ? globalThis.crypto : null);
    const dbName = opts.dbName || DEFAULT_DB_NAME;
    const fault = typeof opts.fault === "function" ? opts.fault : () => {};
    let dbPromise;

    function db() {
      if (!dbPromise) dbPromise = openDatabase(indexedDB,dbName);
      return dbPromise;
    }

    async function readActive(region) {
      const database = await db();
      const tx = database.transaction(STORES.meta,"readonly");
      const done = transactionDone(tx);
      const record = await requestResult(tx.objectStore(STORES.meta).get(region));
      await done;
      return record || null;
    }

    async function listGeneration(region,generation) {
      const database = await db();
      const tx = database.transaction(STORES.files,"readonly");
      const done = transactionDone(tx);
      const request = tx.objectStore(STORES.files).index("byRegionGeneration").getAll([region,generation]);
      const records = await requestResult(request);
      await done;
      return records;
    }

    async function putMember(region,generation,key,value,metadata) {
      fault("before-write",{region,generation,key});
      const bytes = await bytesOf(value);
      const database = await db();
      const tx = database.transaction(STORES.files,"readwrite");
      tx.objectStore(STORES.files).put({
        region,generation,key,bytes:bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),
        size:metadata.size,sha256:metadata.sha256,verified:false
      });
      await transactionDone(tx);
      fault("after-write",{region,generation,key});
    }

    async function readMember(region,generation,key) {
      const database = await db();
      const tx = database.transaction(STORES.files,"readonly");
      const done = transactionDone(tx);
      const result = await requestResult(tx.objectStore(STORES.files).get([region,generation,key]));
      await done;
      return result || null;
    }

    async function deleteGeneration(region,generation) {
      const database = await db();
      const tx = database.transaction(STORES.files,"readwrite");
      const store = tx.objectStore(STORES.files);
      const index = store.index("byRegionGeneration");
      const range = IDBKeyRange.only([region,generation]);
      await new Promise((resolve,reject) => {
        const request = index.openKeyCursor(range);
        request.onerror = () => reject(request.error || new Error("Could not enumerate generation"));
        request.onsuccess = () => {
          const cursor = request.result;
          if (!cursor) return resolve();
          store.delete(cursor.primaryKey);
          cursor.continue();
        };
      });
      await transactionDone(tx);
    }

    async function verifyGeneration(manifest,generation) {
      if (!cryptoApi || !cryptoApi.subtle) throw new Error("Web Crypto SHA-256 is unavailable");
      const invalid = [];
      const valid = [];
      for (const file of manifest.files) {
        const record = await readMember(manifest.region,generation,file.key);
        if (!record || record.size !== file.size || !record.bytes || record.bytes.byteLength !== file.size) {
          invalid.push(file.key); continue;
        }
        const digest = await cryptoApi.subtle.digest("SHA-256",record.bytes);
        const actual = Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,"0")).join("");
        if (actual !== file.sha256.toLowerCase()) invalid.push(file.key);
        else valid.push(file.key);
      }
      return {ok:invalid.length===0,invalidKeys:invalid,verifiedKeys:valid};
    }

    async function commitGeneration(manifest,generation,expectedActiveGeneration) {
      fault("before-commit",{region:manifest.region,generation});
      const database = await db();
      const tx = database.transaction([STORES.meta,STORES.files],"readwrite");
      const metaStore = tx.objectStore(STORES.meta);
      const fileStore = tx.objectStore(STORES.files);
      const metaRequest = metaStore.get(manifest.region);
      metaRequest.onsuccess = () => {
        const current = metaRequest.result || null;
        const actualGeneration = current ? current.activeGeneration || null : null;
        if (actualGeneration !== (expectedActiveGeneration || null)) {
          try { tx.abort(); } catch (_) {}
          return;
        }
        fileStore.index("byRegionGeneration").openCursor(IDBKeyRange.only([manifest.region,generation])).onsuccess = event => {
          const cursor = event.target.result;
          if (cursor) {
            const value = cursor.value;
            value.verified = true;
            cursor.update(value);
            cursor.continue();
          }
        };
        metaStore.put({
          region:manifest.region,
          activeGeneration:generation,
          version:manifest.version,
          schemaVersion:1,
          fileCount:manifest.files.length,
          committedAt:new Date().toISOString()
        });
      };
      try {
        await transactionDone(tx);
      } catch (error) {
        if (error && error.name === "AbortError") {
          const latest = await readActive(manifest.region);
          if ((latest ? latest.activeGeneration || null : null) !== (expectedActiveGeneration || null)) {
            const conflict = new Error("Active generation changed; stale commit rejected");
            conflict.code = "STALE_GENERATION";
            throw conflict;
          }
        }
        throw error;
      }
      fault("after-commit",{region:manifest.region,generation});
      return readActive(manifest.region);
    }

    async function stageAndCommit(manifest,generation,downloadMember,options) {
      keyList(manifest);
      if (typeof generation !== "string" || !generation) throw new TypeError("A unique generation ID is required");
      if (typeof downloadMember !== "function") throw new TypeError("downloadMember callback is required");
      const opts2 = options || {};
      const active = await readActive(manifest.region);
      const expected = Object.prototype.hasOwnProperty.call(opts2,"expectedActiveGeneration")
        ? opts2.expectedActiveGeneration : (active ? active.activeGeneration || null : null);
      const previous = active ? active.activeGeneration || null : null;
      if (expected !== previous) {
        const conflict = new Error("Active generation changed before staging");
        conflict.code = "STALE_GENERATION";
        throw conflict;
      }
      try {
        for (const file of manifest.files) {
          if (opts2.signal && opts2.signal.aborted) throw new DOMException("Download aborted","AbortError");
          const payload = await downloadMember(file,{signal:opts2.signal});
          await putMember(manifest.region,generation,file.key,payload,file);
        }
        const verification = await verifyGeneration(manifest,generation);
        if (!verification.ok) {
          const error = new Error("Staged generation failed integrity verification: " + verification.invalidKeys.join(","));
          error.code = "INTEGRITY_FAILED";
          throw error;
        }
        return await commitGeneration(manifest,generation,expected);
      } catch (error) {
        const normalized = error && error.name === "QuotaExceededError"
          ? {code:"QUOTA_EXCEEDED"} : error && error.name === "AbortError"
            ? {code:"ABORTED"} : {code:error.code || "STAGING_FAILED"};
        return Promise.reject(Object.assign(error instanceof Error ? error : new Error(String(error)),{
          recovery:normalized,
          activeGenerationPreserved:((await readActive(manifest.region)) || {}).activeGeneration === previous
        }));
      }
    }

    async function repair(manifest,newGeneration,downloadMember,options) {
      keyList(manifest);
      const active = await readActive(manifest.region);
      if (!active || !active.activeGeneration) throw new Error("No active generation to repair");
      const oldGeneration = active.activeGeneration;
      const records = await listGeneration(manifest.region,oldGeneration);
      const recordMap = Object.fromEntries(records.map(record=>[record.key,record.bytes]));
      const verification = await verifyGeneration(manifest,oldGeneration);
      const invalid = new Set(verification.invalidKeys);
      const opts2 = options || {};
      return stageAndCommit(manifest,newGeneration,async(file,ctx) => {
        if (!invalid.has(file.key)) {
          const record = await readMember(manifest.region,oldGeneration,file.key);
          if (!record) throw new Error("Verified source member disappeared: " + file.key);
          return record.bytes;
        }
        return downloadMember(file,ctx);
      },Object.assign({},opts2,{expectedActiveGeneration:oldGeneration,repair:{downloadKeys:[...invalid]}}));
    }

    async function removeStaging(region,generation) {
      const active = await readActive(region);
      if (active && active.activeGeneration === generation) {
        throw new Error("Refusing to remove active package generation");
      }
      await deleteGeneration(region,generation);
    }

    async function getStatus(region) {
      const active = await readActive(region);
      if (!active) return {region,installed:false,activeGeneration:null};
      return {region,installed:true,activeGeneration:active.activeGeneration,version:active.version,fileCount:active.fileCount};
    }

    return Object.freeze({readActive,listGeneration,readMember,verifyGeneration,stageAndCommit,repair,removeStaging,getStatus,close:async()=>{if(dbPromise){(await dbPromise).close();dbPromise=null;}}});
  }

  return Object.freeze({createRepository,openDatabase,DB_VERSION,DEFAULT_DB_NAME});
});
