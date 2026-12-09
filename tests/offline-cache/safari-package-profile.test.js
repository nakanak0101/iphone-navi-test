import assert from "node:assert/strict";
import test from "node:test";
import { createHash, webcrypto } from "node:crypto";
import Store from "../../experiments/offline-cache/indexeddb-package-store.js";
import Recovery from "../../experiments/offline-cache/recovery-contract.js";

const MiB = 1024 * 1024;
const digest = bytes => createHash("sha256").update(bytes).digest("hex");
const makeBytes = (size, seed = 17) => {
  const value = new Uint8Array(size);
  let state = seed >>> 0;
  for (let i = 0; i < value.length; i++) {
    state = (1664525 * state + 1013904223) >>> 0;
    value[i] = state >>> 24;
  }
  return value;
};
const fakeKeyRange = { only: value => ({ value }) };

function fakeIndexedDB() {
  const state = {
    meta: new Map(), files: new Map(), locks: new Map(),
    generations: new Map(), transferStates: new Map(), transferChunks: new Map()
  };
  const clone = value => value == null ? value : structuredClone(value);
  const key = value => Array.isArray(value) ? JSON.stringify(value) : String(value);
  const names = {
    regionMeta: "meta", packageFiles: "files", regionLocks: "locks",
    packageGenerations: "generations", downloadStates: "transferStates",
    downloadChunks: "transferChunks"
  };
  const primary = (name, value) => {
    if (name === "regionMeta" || name === "regionLocks") return value.region;
    if (name === "packageGenerations") return [value.region, value.generation];
    if (name === "packageFiles" || name === "downloadStates") return [value.region, value.generation, value.key];
    return [value.region, value.generation, value.key, value.offset];
  };
  let tail = Promise.resolve();
  class Tx {
    constructor(mode) {
      this.mode = mode; this.error = null; this.pending = 0; this.finished = false;
      this.oncomplete = null; this.onabort = null; this.onerror = null;
      this.ready = mode === "readwrite" ? (tail = tail.then(() => this.snapshot())) : Promise.resolve().then(() => this.snapshot());
      queueMicrotask(() => this.finish());
    }
    snapshot() {
      this.maps = {};
      for (const name of Object.keys(state)) this.maps[name] = new Map([...state[name]].map(([k,v]) => [k,clone(v)]));
      this.finish();
    }
    request(fn) {
      this.pending++;
      const req = { result: undefined, error: null, onsuccess: null, onerror: null };
      this.ready.then(() => {
        try { req.result = fn(); req.onsuccess?.({target:req}); }
        catch (error) { req.error=error; req.onerror?.({target:req}); this.abort(error); }
        finally { this.pending--; this.finish(); }
      });
      return req;
    }
    objectStore(name) {
      const selected = names[name];
      if (!selected) throw new Error("Unknown store "+name);
      const map = () => this.maps[selected];
      const cursor = (range,indexName) => {
        this.pending++;
        const req = { result:null, onsuccess:null, onerror:null };
        this.ready.then(() => {
          const value = range?.value;
          const entries = [...map().entries()].filter(([,record]) => {
            if (!range) return true;
            if (indexName === "byTransfer") return record.region===value[0]&&record.generation===value[1]&&record.key===value[2];
            return record.region===value[0]&&record.generation===value[1];
          });
          let i=0;
          const next=()=>queueMicrotask(()=>{
            const entry=entries[i++];
            if (!entry) { req.result=null; req.onsuccess?.({target:req}); this.pending--; this.finish(); return; }
            const [id,val]=entry;
            req.result={value:clone(val),primaryKey:id,
              update:nextVal=>map().set(id,clone(nextVal)),delete:()=>map().delete(id),continue:next};
            req.onsuccess?.({target:req});
          });
          next();
        });
        return req;
      };
      const request = fn => this.request(fn);
      return {
        get:k=>request(()=>clone(map().get(key(k)))),
        getAll:k=>request(()=>[...map().values()].filter(v=>!k||true).map(clone)),
        put:v=>request(()=>{if(this.mode!=="readwrite")throw new Error("readonly transaction");const id=key(primary(name,v));map().set(id,clone(v));return id;}),
        delete:k=>request(()=>map().delete(key(k))),
        openCursor:r=>cursor(r,null), openKeyCursor:r=>cursor(r,null),
        index:indexName=>({
          getAll:k=>request(()=>[...map().values()].filter(v=>indexName==="byTransfer"?
            v.region===k[0]&&v.generation===k[1]&&v.key===k[2]:
            v.region===k[0]&&v.generation===k[1]).map(clone)),
          openCursor:r=>cursor(r,indexName),openKeyCursor:r=>cursor(r,indexName)
        })
      };
    }
    abort(error) { this.error=error||new DOMException("aborted","AbortError"); this.aborted=true; this.finish(true); }
    finish(force=false) {
      if(this.finished||(!force&&(!this.maps||this.pending>0))) return;
      this.finished=true;
      queueMicrotask(()=>{
        if(this.aborted) this.onabort?.();
        else {
          if(this.mode==="readwrite") for(const name of Object.keys(state)) state[name]=this.maps[name];
          this.oncomplete?.();
        }
      });
    }
  }
  const indexedDB={open(){
    const req={result:null,onsuccess:null,onerror:null,onupgradeneeded:null,onblocked:null};
    queueMicrotask(()=>{
      req.result={objectStoreNames:{contains:()=>true},createObjectStore:()=>({createIndex(){}}),
        transaction:(names,mode)=>new Tx(mode),close(){},onversionchange:null};
      req.onupgradeneeded?.({target:req});req.onsuccess?.({target:req});
    });
    return req;
  }};
  return {indexedDB,state};
}

function harness() {
  const fake=fakeIndexedDB();
  const repository=Store.createRepository({
    indexedDB:fake.indexedDB,IDBKeyRange:fakeKeyRange,crypto:webcrypto,
    dbName:"safari-memory-profile",ownerId:"profile-test"
  });
  return {fake,repository};
}

test("Safari profile records per-file staging peak, final stored bytes and digest verification", async () => {
  const {repository,fake}=harness();
  const sizes = [1*MiB, 4*MiB, 8*MiB];
  const files = sizes.map((size,index)=>({key:"payload-"+index,path:"payload-"+index+".bin",size,sha256:digest(makeBytes(size,index+1))}));
  const manifest = Recovery.createIntegrityManifest({region:"chiba",version:"safari-profile-v1",files});
  const downloaded = new Map(files.map((file,index)=>[file.key,makeBytes(sizes[index],index+1)]));
  let currentPayloadBytes=0,peakPayloadBytes=0,downloadCount=0;
  const result = await repository.stageAndCommit(manifest,"safari-profile-generation",async file=>{
    const payload=downloaded.get(file.key);
    currentPayloadBytes += payload.byteLength;
    peakPayloadBytes = Math.max(peakPayloadBytes,currentPayloadBytes);
    downloadCount++;
    return payload;
  });
  assert.equal(result.region,"chiba");
  assert.equal(downloadCount,3);
  assert.equal((await repository.getStatus("chiba")).installed,true);
  const stored = [...fake.state.files.values()];
  const storedBytes = stored.reduce((sum,record)=>sum+record.bytes.byteLength,0);
  assert.equal(storedBytes,sizes.reduce((sum,size)=>sum+size,0));
  const verified=await repository.verifyGeneration(manifest,"safari-profile-generation");
  assert.equal(verified.ok,true);
  const report={
    scenario:"Node fake IndexedDB profile; not an iPhone Safari measurement",
    payloadBytes:sizes.reduce((sum,size)=>sum+size,0),
    payloadMiB:Number((sizes.reduce((sum,size)=>sum+size,0)/MiB).toFixed(2)),
    syntheticLargestFileMiB:8,
    peakConcurrentDownloaderPayloadMiB:Number((peakPayloadBytes/MiB).toFixed(2)),
    storedIndexedDbBytes:storedBytes,
    downloaderCalls:downloadCount,
    sha256VerificationPassed:verified.ok
  };
  assert.equal(report.peakConcurrentDownloaderPayloadMiB,8);
  assert.equal(report.storedIndexedDbBytes,13*MiB);
  assert.equal(report.sha256VerificationPassed,true);
});

test("quota failure preserves the previously active package and exposes a typed recovery result", async()=>{
  const {repository}=harness();
  const originalBytes=makeBytes(128*1024,5);
  const original=Recovery.createIntegrityManifest({region:"chiba",version:"stable-v1",files:[
    {key:"routing",path:"routing.bin",size:originalBytes.byteLength,sha256:digest(originalBytes)}
  ]});
  await repository.stageAndCommit(original,"stable-generation",async()=>originalBytes);
  const nextBytes=makeBytes(256*1024,8);
  const next=Recovery.createIntegrityManifest({region:"chiba",version:"next-v2",files:[
    {key:"routing",path:"routing.bin",size:nextBytes.byteLength,sha256:digest(nextBytes)}
  ]});
  const fakeQuotaError=new DOMException("simulated storage limit","QuotaExceededError");
  await assert.rejects(repository.stageAndCommit(next,"next-generation",async()=>{throw fakeQuotaError;}),error=>
    error.recovery?.code==="QUOTA_EXCEEDED"&&error.activeGenerationPreserved===true
  );
  assert.equal((await repository.getStatus("chiba")).activeGeneration,"stable-generation");
});
