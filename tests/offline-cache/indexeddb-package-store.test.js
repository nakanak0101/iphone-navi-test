import assert from "node:assert/strict";
import test from "node:test";
import { createHash, webcrypto } from "node:crypto";
import Store from "../../experiments/offline-cache/indexeddb-package-store.js";
import Recovery from "../../experiments/offline-cache/recovery-contract.js";

const digest=value=>createHash("sha256").update(value).digest("hex");
const bytes=value=>new TextEncoder().encode(value);
const manifestFor=(region,version,entries)=>Recovery.createIntegrityManifest({region,version,files:entries.map(([key,value])=>({key,path:key+".bin",size:bytes(value).length,sha256:digest(value)}))});

function makeIndexedDB(){
  const state={meta:new Map(),files:new Map()};
  let failNextWrite=false,failNextCommit=false;
  const clone=value=>value==null?value:structuredClone(value);
  const keyOf=value=>Array.isArray(value)?JSON.stringify(value):String(value);
  class Transaction{
    constructor(mode){
      this.mode=mode;this.error=null;this.aborted=false;this.pending=0;this.finished=false;
      this.oncomplete=null;this.onabort=null;this.onerror=null;
      this.maps={meta:new Map([...state.meta].map(([k,v])=>[k,clone(v)])),files:new Map([...state.files].map(([k,v])=>[k,clone(v)]))};
      queueMicrotask(()=>this.finishIfIdle());
    }
    objectStore(name){
      const tx=this,map=name==="regionMeta"?tx.maps.meta:tx.maps.files;
      const primary=value=>name==="regionMeta"?value.region:[value.region,value.generation,value.key];
      const lookup=key=>name==="regionMeta"?key:keyOf(key);
      const request=fn=>{
        tx.pending++;
        const req={result:undefined,error:null,onsuccess:null,onerror:null};
        queueMicrotask(()=>{
          try{req.result=fn();req.onsuccess&&req.onsuccess({target:req});}
          catch(error){req.error=error;req.onerror&&req.onerror({target:req});tx.abort(error);}
          finally{tx.pending--;tx.finishIfIdle();}
        });
        return req;
      };
      const cursorFor=range=>{
        const members=[...map.entries()].filter(([,v])=>v.region===range.value[0]&&v.generation===range.value[1]);
        let index=0;
        const req={result:null,onsuccess:null,onerror:null};
        const advance=()=>queueMicrotask(()=>{
          const entry=members[index++];
          req.result=entry?{
            value:clone(entry[1]),
            primaryKey:entry[0],
            update:value=>{map.set(lookup(primary(value)),clone(value));},
            continue:advance
          }:null;
          req.onsuccess&&req.onsuccess({target:req});
        });
        advance();return req;
      };
      const store={
        get:key=>request(()=>clone(map.get(lookup(key)))),
        put:value=>request(()=>{
          if(tx.mode!=="readwrite")throw new Error("readonly transaction");
          if(failNextWrite){failNextWrite=false;throw new DOMException("simulated quota exhaustion","QuotaExceededError");}
          const key=lookup(primary(value));map.set(key,clone(value));return key;
        }),
        delete:key=>request(()=>map.delete(lookup(key))),
        index:()=>({
          getAll:key=>request(()=>[...map.values()].filter(v=>v.region===key[0]&&v.generation===key[1]).map(clone)),
          openCursor:cursorFor,
          openKeyCursor:range=>cursorFor(range)
        })
      };
      return store;
    }
    abort(error){this.aborted=true;this.error=error||new DOMException("aborted","AbortError");this.finishIfIdle(true);}
    finishIfIdle(force=false){
      if(this.finished||(!force&&this.pending>0))return;
      this.finished=true;
      queueMicrotask(()=>{
        if(this.aborted){this.onabort&&this.onabort();}
        else if(this.mode==="readwrite"&&failNextCommit){failNextCommit=false;this.error=new DOMException("simulated transaction commit failure","AbortError");this.onabort&&this.onabort();}
        else{state.meta=this.maps.meta;state.files=this.maps.files;this.oncomplete&&this.oncomplete();}
      });
    }
  }
  const indexedDB={open(){
    const request={result:null,onsuccess:null,onerror:null,onupgradeneeded:null,onblocked:null};
    queueMicrotask(()=>{
      request.result={
        objectStoreNames:{contains:()=>true},
        createObjectStore:()=>({createIndex(){}}),
        transaction:(stores,mode)=>new Transaction(mode),
        close(){}
      };
      request.onupgradeneeded&&request.onupgradeneeded({target:request});
      request.onsuccess&&request.onsuccess({target:request});
    });
    return request;
  }};
  return {
    indexedDB,state,
    failWrite(){failNextWrite=true;},
    failCommit(){failNextCommit=true;},
    corrupt(region,generation,key,value){
      const id=keyOf([region,generation,key]),record=state.files.get(id);
      assert.ok(record,"record to corrupt must exist");
      record.bytes=bytes(value).buffer;
      record.size=bytes(value).length;
    },
    delete(region,generation,key){state.files.delete(keyOf([region,generation,key]));}
  };
}
function harness(){
  const fake=makeIndexedDB();
  const repo=Store.createRepository({indexedDB:fake.indexedDB,crypto:webcrypto,dbName:"test-db"});
  return {fake,repo};
}

test("new package is staged separately; active pointer changes only after all files verify",async()=>{
  const {fake,repo}=harness();
  const v1=manifestFor("chiba","v1",[["map","old-map"],["route","old-route"]]);
  await repo.stageAndCommit(v1,"g1",async file=>bytes(file.key==="map"?"old-map":"old-route"));
  const v2=manifestFor("chiba","v2",[["map","new-map"],["route","new-route"]]);
  let observed=[];
  await repo.stageAndCommit(v2,"g2",async file=>{
    observed.push((await repo.getStatus("chiba")).activeGeneration);
    return bytes(file.key==="map"?"new-map":"new-route");
  });
  assert.deepEqual(observed,["g1","g1"]);
  assert.equal((await repo.getStatus("chiba")).activeGeneration,"g2");
  assert.equal(fake.state.files.size,4);
});

test("quota failure during staging preserves active generation and its bytes",async()=>{
  const {fake,repo}=harness();
  const old=manifestFor("chiba","v1",[["map","safe"]]);
  await repo.stageAndCommit(old,"g1",async()=>bytes("safe"));
  fake.failWrite();
  const next=manifestFor("chiba","v2",[["map","larger"]]);
  await assert.rejects(repo.stageAndCommit(next,"g2",async()=>bytes("larger")),error=>error.recovery.code==="QUOTA_EXCEEDED"&&error.activeGenerationPreserved);
  assert.equal((await repo.getStatus("chiba")).activeGeneration,"g1");
  assert.equal(new TextDecoder().decode((await repo.readMember("chiba","g1","map")).bytes),"safe");
});

test("abort after partial staging does not publish incomplete generation",async()=>{
  const {repo}=harness();
  const old=manifestFor("chiba","v1",[["map","safe"]]);
  await repo.stageAndCommit(old,"g1",async()=>bytes("safe"));
  const partial=manifestFor("chiba","v2",[["map","next"],["route","next-route"]]);
  await assert.rejects(repo.stageAndCommit(partial,"g2",async file=>{
    if(file.key==="route")throw new DOMException("user cancelled","AbortError");
    return bytes("next");
  }),error=>error.recovery.code==="ABORTED"&&error.activeGenerationPreserved);
  assert.equal((await repo.getStatus("chiba")).activeGeneration,"g1");
  assert.equal(await repo.readMember("chiba","g2","map")!==null,true);
});

test("repair redownloads only corrupted file and copies healthy members",async()=>{
  const {fake,repo}=harness();
  const manifest=manifestFor("chiba","v1",[["map","map-data"],["route","route-data"],["style","style-data"]]);
  const content={map:"map-data",route:"route-data",style:"style-data"};
  await repo.stageAndCommit(manifest,"g1",async file=>bytes(content[file.key]));
  fake.corrupt("chiba","g1","route","BROKEN");
  const requested=[];
  await repo.repair(manifest,"g2",async file=>{
    requested.push(file.key);
    return bytes(content[file.key]);
  });
  assert.deepEqual(requested,["route"]);
  assert.equal((await repo.getStatus("chiba")).activeGeneration,"g2");
  const repaired=await repo.verifyGeneration(manifest,"g2");
  assert.equal(repaired.ok,true);
  assert.equal(new TextDecoder().decode((await repo.readMember("chiba","g1","map")).bytes),"map-data");
});

test("missing single member is repaired without downloading other files",async()=>{
  const {fake,repo}=harness();
  const manifest=manifestFor("chiba","v1",[["map","map-data"],["route","route-data"]]);
  await repo.stageAndCommit(manifest,"g1",async file=>bytes(file.key==="map"?"map-data":"route-data"));
  fake.delete("chiba","g1","map");
  const requested=[];
  await repo.repair(manifest,"g2",async file=>{requested.push(file.key);return bytes("map-data");});
  assert.deepEqual(requested,["map"]);
  assert.equal((await repo.verifyGeneration(manifest,"g2")).ok,true);
});

test("failed atomic commit leaves previous active pointer intact",async()=>{
  const {fake,repo}=harness();
  const old=manifestFor("chiba","v1",[["map","old"]]);
  await repo.stageAndCommit(old,"g1",async()=>bytes("old"));
  fake.failCommit();
  const next=manifestFor("chiba","v2",[["map","new"]]);
  await assert.rejects(repo.stageAndCommit(next,"g2",async()=>bytes("new")),error=>error.activeGenerationPreserved);
  assert.equal((await repo.getStatus("chiba")).activeGeneration,"g1");
});

test("cleanup refuses the active generation and removes abandoned staging only",async()=>{
  const {repo}=harness();
  const manifest=manifestFor("chiba","v1",[["map","map-data"]]);
  await repo.stageAndCommit(manifest,"g1",async()=>bytes("map-data"));
  await assert.rejects(repo.removeStaging("chiba","g1"),/active/);
  const next=manifestFor("chiba","v2",[["map","new"]]);
  await assert.rejects(repo.stageAndCommit(next,"g2",async()=>{throw new Error("network down");}));
  await repo.removeStaging("chiba","g2");
  assert.equal((await repo.getStatus("chiba")).activeGeneration,"g1");
  assert.equal(await repo.readMember("chiba","g2","map"),null);
});

test("caller can reject stale generation before writing",async()=>{
  const {repo}=harness();
  const m1=manifestFor("chiba","v1",[["map","old"]]);
  await repo.stageAndCommit(m1,"g1",async()=>bytes("old"));
  const m2=manifestFor("chiba","v2",[["map","new"]]);
  await assert.rejects(repo.stageAndCommit(m2,"g2",async()=>bytes("new"),{expectedActiveGeneration:"stale"}),error=>error.code==="STALE_GENERATION");
  assert.equal((await repo.getStatus("chiba")).activeGeneration,"g1");
});
