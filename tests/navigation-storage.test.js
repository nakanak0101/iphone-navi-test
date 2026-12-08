import assert from "node:assert/strict";
import { createTrackRepository, openTrackDatabase, trackDatabaseConstants } from "../experiments/navigation-storage.js";
class Request {
  constructor(run) {
    this.onsuccess=null; this.onerror=null;
    this.listeners={success:[],error:[]};
    queueMicrotask(()=>{
      try { this.result=run(); this.onsuccess?.(); for(const fn of this.listeners.success)fn(); }
      catch(e) { this.error=e; this.onerror?.(); for(const fn of this.listeners.error)fn(); }
    });
  }
  addEventListener(type,listener) { if(this.listeners[type])this.listeners[type].push(listener); }
}
class Store {
  constructor(data,keyPath,indexes={}) { this.data=data; this.keyPath=keyPath; this.indexes=indexes; }
  key(value) { return Array.isArray(this.keyPath)?this.keyPath.map(k=>value[k]).join("|"):value[this.keyPath]; }
  add(v) { return new Request(()=>{ const k=this.key(v); if(this.data.has(k))throw Error("ConstraintError"); this.data.set(k,structuredClone(v)); return k; }); }
  put(v) { return new Request(()=>{ const k=this.key(v); this.data.set(k,structuredClone(v)); return k; }); }
  get(k) { return new Request(()=>structuredClone(this.data.get(k))); }
  getAll() { return new Request(()=>[...this.data.values()].map(value => structuredClone(value))); }
  delete(k) { return new Request(()=>this.data.delete(Array.isArray(k)?k.join("|"):k)); }
  createIndex(name,keyPath) { this.indexes[name]=keyPath; }
  index(name) { const path=this.indexes[name]; return { getAll:v=>new Request(()=>[...this.data.values()].filter(x=>x[path]===v).map(value => structuredClone(value))), getAllKeys:v=>new Request(()=>[...this.data.values()].filter(x=>x[path]===v).map(x=>this.key(x))) }; }
}
class FakeDb {
  constructor() { this.stores=new Map(); this.objectStoreNames={contains:n=>this.stores.has(n)}; this.failNextWrite=null; }
  createObjectStore(n,o) { const s=new Store(new Map(),o.keyPath); this.stores.set(n,s); return s; }
  transaction(names) {
    const db=this; let pending=0, complete=false, aborted=false; const snapshots=new Map();
    for(const n of names) snapshots.set(n,new Map([...db.stores.get(n).data].map(([k,v])=>[k,structuredClone(v)])));
    const tx={ error:null, oncomplete:null,onabort:null,onerror:null,
      objectStore(n) {
        const original=db.stores.get(n), snapshot=snapshots.get(n);
        const proxy=new Store(snapshot,original.keyPath,{...original.indexes});
        const trackRequest = request => {
          pending++;
          request.addEventListener("success",()=>{ pending--; schedule(); });
          request.addEventListener("error",()=>{
            pending--;
            if(!aborted&&!complete) { tx.error=request.error||new Error("IndexedDB request failed"); tx.abort(); }
            schedule();
          });
          return request;
        };
        for(const method of ["add","put","delete","get","getAll"]) {
          const old=proxy[method].bind(proxy);
          proxy[method]=(...args)=>{
            if(["add","put","delete"].includes(method) && db.failNextWrite) {
              const error=db.failNextWrite; db.failNextWrite=null;
              return trackRequest(new Request(()=>{ throw error; }));
            }
            return trackRequest(old(...args));
          };
        }
        const originalIndex=proxy.index.bind(proxy);
        proxy.index=name=>{
          const index=originalIndex(name);
          return {
            getAll:(...args)=>trackRequest(index.getAll(...args)),
            getAllKeys:(...args)=>trackRequest(index.getAllKeys(...args))
          };
        };
        return proxy;
      },
      abort(){ if(aborted||complete)return; aborted=true; queueMicrotask(()=>tx.onabort?.()); },
    };
    const schedule=()=>queueMicrotask(()=>{ if(!complete&&!aborted&&pending===0){complete=true; for(const [n,m]of snapshots)db.stores.get(n).data=m;tx.oncomplete?.();} });
    queueMicrotask(schedule); return tx;
  }
}
const fakeFactory={open(){const req={};queueMicrotask(()=>{const db=new FakeDb();req.result=db;req.onupgradeneeded?.();req.onsuccess?.();});return req;}};
const db=await openTrackDatabase(fakeFactory); const repo=createTrackRepository(db);
const t=await repo.createTrack({trackId:"unit-track",name:"Test"});assert.equal(t.pointCount,0);
const p=(timestampMs,longitude=140)=>({timestampMs,latitude:35,longitude,accuracyM:4});
const quotaError=Object.assign(new Error("quota exceeded"),{name:"QuotaExceededError"});
db.failNextWrite=quotaError;
await assert.rejects(
  repo.appendBatch("unit-track",[p(50)],{segmentId:0,distanceDeltaM:1}),
  error=>error.name==="QuotaExceededError" && error.cause===quotaError
);
assert.equal((await repo.getTrack("unit-track")).pointCount,0);
assert.equal((await repo.readPoints("unit-track")).length,0);
assert.deepEqual(await repo.appendBatch("unit-track",[p(100),p(200,140.0001)],{segmentId:0,distanceDeltaM:12}),{pointCount:2,lastSequence:1,distanceM:12});
await assert.rejects(repo.appendBatch("unit-track",[p(300),{...p(400),latitude:95}],{segmentId:0}),/Invalid GPS point/);
assert.equal((await repo.getTrack("unit-track")).pointCount,2);
assert.equal((await repo.readPoints("unit-track")).length,2);
await assert.rejects(repo.appendBatch("unit-track",[p(200)],{segmentId:0}),/timestamps/);
assert.deepEqual(await repo.appendBatch("unit-track",[p(300)],{segmentId:1,distanceDeltaM:5}),{pointCount:3,lastSequence:2,distanceM:17});
assert.equal((await repo.readPoints("unit-track")).map(x=>x.segmentId).join(","),"0,0,1");
await repo.finishTrack("unit-track","interrupted");assert.equal((await repo.getTrack("unit-track")).state,"interrupted");
await repo.createTrack({trackId:"other"});await repo.deleteTrack("unit-track");
assert.equal(await repo.getTrack("unit-track"),null);assert.equal((await repo.readPoints("unit-track")).length,0);
assert.equal((await repo.getTrack("other")).trackId,"other");db.close?.();
console.log("navigation-storage: PASS",trackDatabaseConstants);
