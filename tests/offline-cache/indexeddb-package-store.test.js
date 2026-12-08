import assert from "node:assert/strict";
import test from "node:test";
import { createHash, webcrypto } from "node:crypto";
import Store from "../../experiments/offline-cache/indexeddb-package-store.js";
import Recovery from "../../experiments/offline-cache/recovery-contract.js";
import Resume from "../../experiments/offline-cache/http-range-resume.js";

const bytes=value=>new TextEncoder().encode(value);
const digest=value=>createHash("sha256").update(value).digest("hex");
const manifestFor=(region,version,entries)=>Recovery.createIntegrityManifest({
  region,version,files:entries.map(([key,value])=>({key,path:key+".bin",size:bytes(value).length,sha256:digest(value)}))
});
const fakeKeyRange={only:value=>({value})};

function makeIndexedDB(){
  const state={
    meta:new Map(),files:new Map(),locks:new Map(),
    generations:new Map(),transferStates:new Map(),transferChunks:new Map()
  };
  let failNextWrite=false,failNextCommit=false;
  const clone=value=>value==null?value:structuredClone(value);
  const keyOf=value=>Array.isArray(value)?JSON.stringify(value):String(value);
  const mapName=name=>({
    regionMeta:"meta",packageFiles:"files",regionLocks:"locks",
    packageGenerations:"generations",downloadStates:"transferStates",
    downloadChunks:"transferChunks"
  })[name];
  const primary=(name,value)=>{
    if(name==="regionMeta"||name==="regionLocks")return value.region;
    if(name==="packageGenerations")return [value.region,value.generation];
    if(name==="packageFiles"||name==="downloadStates")return [value.region,value.generation,value.key];
    return [value.region,value.generation,value.key,value.offset];
  };
  let readwriteTail=Promise.resolve();
  class Transaction{
    constructor(mode){
      this.mode=mode;this.error=null;this.aborted=false;this.pending=0;this.finished=false;this.ready=false;this.maps=null;
      this.oncomplete=null;this.onabort=null;this.onerror=null;
      this.readyPromise=mode==="readwrite"?(readwriteTail=readwriteTail.then(()=>this.snapshot())):Promise.resolve().then(()=>this.snapshot());
      queueMicrotask(()=>this.finishIfIdle());
    }
    snapshot(){
      this.maps={};
      for(const name of Object.keys(state))this.maps[name]=new Map([...state[name]].map(([k,v])=>[k,clone(v)]));
      this.ready=true;this.finishIfIdle();
    }
    objectStore(name){
      const tx=this,selected=mapName(name);
      if(!selected)throw new Error("Unknown object store: "+name);
      const lookup=key=>keyOf(key);
      const makeCursor=(range,initialMap,indexName)=>{
        tx.pending++;
        const req={result:null,onsuccess:null,onerror:null};
        tx.readyPromise.then(()=>{
          if(tx.aborted){tx.pending--;tx.finishIfIdle();return;}
          const map=tx.maps[selected];
          const matches=(record)=>{
            if(!range)return true;
            const value=range.value;
            if(indexName==="byRegion")return record.region===value;
            if(indexName==="byTransfer")return record.region===value[0]&&record.generation===value[1]&&record.key===value[2];
            return record.region===value[0]&&record.generation===value[1];
          };
          const entries=[...map.entries()].filter(([,record])=>matches(record));
          let index=0;
          const advance=()=>{
            queueMicrotask(()=>{
              const entry=entries[index++];
              if(!entry){req.result=null;req.onsuccess&&req.onsuccess({target:req});tx.pending--;tx.finishIfIdle();return;}
              const [id,value]=entry;
              req.result={
                value:clone(value),primaryKey:id,
                update:next=>map.set(lookup(primary(name,next)),clone(next)),
                delete:()=>map.delete(id),
                continue:advance
              };
              req.onsuccess&&req.onsuccess({target:req});
            });
          };
          advance();
        });
        return req;
      };
      const request=fn=>{
        tx.pending++;
        const req={result:undefined,error:null,onsuccess:null,onerror:null};
        tx.readyPromise.then(()=>{
          if(tx.aborted){tx.pending--;tx.finishIfIdle();return;}
          const map=tx.maps[selected];
          try{req.result=fn(map);req.onsuccess&&req.onsuccess({target:req});}
          catch(error){req.error=error;req.onerror&&req.onerror({target:req});tx.abort(error);}
          finally{tx.pending--;tx.finishIfIdle();}
        });
        return req;
      };
      return {
        get:key=>request(map=>clone(map.get(lookup(key)))),
        getAll:()=>request(map=>[...map.values()].map(clone)),
        put:value=>request(map=>{
          if(tx.mode!=="readwrite")throw new Error("readonly transaction");
          if((selected==="files"||selected==="transferChunks")&&failNextWrite){
            failNextWrite=false;throw new DOMException("simulated quota exhaustion","QuotaExceededError");
          }
          const id=lookup(primary(name,value));map.set(id,clone(value));return id;
        }),
        delete:key=>request(map=>map.delete(lookup(key))),
        openCursor:range=>makeCursor(range,tx.maps&&tx.maps[selected],null),
        openKeyCursor:range=>makeCursor(range,tx.maps&&tx.maps[selected],null),
        index:indexName=>({
          getAll:key=>request(map=>[...map.values()].filter(record=>{
            if(indexName==="byRegion")return record.region===key;
            if(indexName==="byTransfer")return record.region===key[0]&&record.generation===key[1]&&record.key===key[2];
            return record.region===key[0]&&record.generation===key[1];
          }).map(clone)),
          openCursor:range=>makeCursor(range,tx.maps&&tx.maps[selected],indexName),
          openKeyCursor:range=>makeCursor(range,tx.maps&&tx.maps[selected],indexName)
        })
      };
    }
    abort(error){this.aborted=true;this.error=error||new DOMException("aborted","AbortError");this.finishIfIdle(true);}
    finishIfIdle(force=false){
      if(this.finished||(!force&&(!this.ready||this.pending>0)))return;
      this.finished=true;
      queueMicrotask(()=>{
        if(this.aborted){this.onabort&&this.onabort();}
        else if(this.mode==="readwrite"&&failNextCommit){
          failNextCommit=false;this.error=new DOMException("simulated commit failure","AbortError");this.onabort&&this.onabort();
        }else{
          if(this.mode==="readwrite")for(const name of Object.keys(state))state[name]=this.maps[name];
          this.oncomplete&&this.oncomplete();
        }
      });
    }
  }
  const indexedDB={open(){
    const request={result:null,onsuccess:null,onerror:null,onupgradeneeded:null,onblocked:null};
    queueMicrotask(()=>{
      request.result={
        objectStoreNames:{contains:()=>true},
        createObjectStore:()=>({createIndex(){}}),
        transaction:(names,mode)=>new Transaction(mode),
        onversionchange:null,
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
      const id=keyOf([region,generation,key]),record=state.files.get(id);assert.ok(record);
      record.bytes=bytes(value).buffer;record.size=bytes(value).length;
    },
    delete(region,generation,key){state.files.delete(keyOf([region,generation,key]));}
  };
}
function harness(options={}){
  const fake=makeIndexedDB();
  let clock=1000;
  const repo=Store.createRepository({
    indexedDB:fake.indexedDB,IDBKeyRange:fakeKeyRange,crypto:webcrypto,dbName:"offline-recovery-test",
    ownerId:options.ownerId || "tab-1",
    now:()=>clock,
    fault:options.fault,
    leaseMs:5000
  });
  return {fake,repo,setClock:value=>{clock=value;}};
}

test("new generation is invisible until complete integrity validation and atomic switch",async()=>{
  const {fake,repo}=harness();
  const old=manifestFor("chiba","v1",[["map","old-map"],["route","old-route"]]);
  await repo.stageAndCommit(old,"g1",async f=>bytes(f.key==="map"?"old-map":"old-route"));
  const next=manifestFor("chiba","v2",[["map","new-map"],["route","new-route"]]);
  const seen=[];
  await repo.stageAndCommit(next,"g2",async f=>{
    seen.push((await repo.getStatus("chiba")).activeGeneration);
    return bytes(f.key==="map"?"new-map":"new-route");
  });
  assert.deepEqual(seen,["g1","g1"]);
  assert.equal((await repo.getStatus("chiba")).activeGeneration,"g2");
  assert.equal(fake.state.files.size,4);
});

test("quota error while writing preserves active package",async()=>{
  const {fake,repo}=harness();
  const old=manifestFor("chiba","v1",[["map","safe"]]);
  await repo.stageAndCommit(old,"g1",async()=>bytes("safe"));
  fake.failWrite();
  const next=manifestFor("chiba","v2",[["map","larger"]]);
  await assert.rejects(repo.stageAndCommit(next,"g2",async()=>bytes("larger")),e=>e.recovery.code==="QUOTA_EXCEEDED"&&e.activeGenerationPreserved);
  assert.equal((await repo.getStatus("chiba")).activeGeneration,"g1");
  assert.equal(new TextDecoder().decode((await repo.readMember("chiba","g1","map")).bytes),"safe");
});

test("network loss or abort after first member leaves old generation active",async()=>{
  const {repo}=harness();
  const old=manifestFor("chiba","v1",[["map","safe"]]);
  await repo.stageAndCommit(old,"g1",async()=>bytes("safe"));
  const next=manifestFor("chiba","v2",[["map","new-map"],["route","new-route"]]);
  await assert.rejects(repo.stageAndCommit(next,"g2",async file=>{
    if(file.key==="route")throw new TypeError("simulated network offline");
    return bytes("new-map");
  }),e=>e.activeGenerationPreserved);
  assert.equal((await repo.getStatus("chiba")).activeGeneration,"g1");
  assert.ok(await repo.readMember("chiba","g2","map"),"partial stage is retained for explicit cleanup/recovery");
});

test("abort signal before next member preserves old generation",async()=>{
  const {repo}=harness(),controller=new AbortController();
  const old=manifestFor("chiba","v1",[["map","safe"]]);
  await repo.stageAndCommit(old,"g1",async()=>bytes("safe"));
  const next=manifestFor("chiba","v2",[["a","A"],["b","B"]]);
  await assert.rejects(repo.stageAndCommit(next,"g2",async(file)=>{
    controller.abort();
    return bytes(file.key==="a"?"A":"B");
  },{signal:controller.signal}),e=>e.recovery.code==="ABORTED"&&e.activeGenerationPreserved);
  assert.equal((await repo.getStatus("chiba")).activeGeneration,"g1");
});

test("only the damaged member is fetched during one-file repair",async()=>{
  const {fake,repo}=harness();
  const manifest=manifestFor("chiba","v1",[["map","map-data"],["route","route-data"],["style","style-data"]]);
  const values={map:"map-data",route:"route-data",style:"style-data"};
  await repo.stageAndCommit(manifest,"g1",async f=>bytes(values[f.key]));
  fake.corrupt("chiba","g1","route","BROKEN");
  const fetched=[];
  await repo.repair(manifest,"g2",async f=>{fetched.push(f.key);return bytes(values[f.key]);});
  assert.deepEqual(fetched,["route"]);
  assert.equal((await repo.verifyGeneration(manifest,"g2")).ok,true);
  assert.equal((await repo.getStatus("chiba")).activeGeneration,"g2");
  assert.equal(new TextDecoder().decode((await repo.readMember("chiba","g1","map")).bytes),"map-data");
});

test("missing member repair fetches only missing key",async()=>{
  const {fake,repo}=harness();
  const manifest=manifestFor("chiba","v1",[["map","map-data"],["route","route-data"]]);
  await repo.stageAndCommit(manifest,"g1",async f=>bytes(f.key==="map"?"map-data":"route-data"));
  fake.delete("chiba","g1","map");
  const fetched=[];
  await repo.repair(manifest,"g2",async f=>{fetched.push(f.key);return bytes("map-data");});
  assert.deepEqual(fetched,["map"]);
  assert.equal((await repo.verifyGeneration(manifest,"g2")).ok,true);
});

test("second tab cannot start concurrent update while region lease is held",async()=>{
  const fake=makeIndexedDB(),gate={release:null,started:null};
  gate.started=new Promise(resolve=>gate.startedResolve=resolve);
  gate.release=new Promise(resolve=>gate.releaseResolve=resolve);
  const make=(id)=>Store.createRepository({indexedDB:fake.indexedDB,IDBKeyRange:fakeKeyRange,crypto:webcrypto,dbName:"tabs",ownerId:id,now:()=>5000,leaseMs:10000});
  const tabA=make("tab-A"),tabB=make("tab-B");
  const mA=manifestFor("chiba","v1",[["map","payload-A"]]);
  const mB=manifestFor("chiba","v1",[["map","payload-B"]]);
  const pending=tabA.stageAndCommit(mA,"gen-A",async()=>{
    gate.startedResolve();
    await gate.release;
    return bytes("payload-A");
  });
  await gate.started;
  let secondDownloadCalled=false;
  await assert.rejects(tabB.stageAndCommit(mB,"gen-B",async()=>{secondDownloadCalled=true;return bytes("payload-B");}),e=>e.code==="REGION_BUSY");
  assert.equal(secondDownloadCalled,false);
  gate.releaseResolve();
  await pending;
  assert.equal((await tabA.getStatus("chiba")).activeGeneration,"gen-A");
});

test("stale compare-and-swap rejects commit after active pointer changes",async()=>{
  const {repo}=harness();
  const v1=manifestFor("chiba","v1",[["map","old"]]);
  await repo.stageAndCommit(v1,"g1",async()=>bytes("old"));
  const v2=manifestFor("chiba","v2",[["map","new"]]);
  await assert.rejects(repo.stageAndCommit(v2,"g2",async()=>bytes("new"),{expectedActiveGeneration:"wrong"}),e=>e.code==="STALE_GENERATION");
  assert.equal((await repo.getStatus("chiba")).activeGeneration,"g1");
});

test("failed IndexedDB commit preserves the previous active generation",async()=>{
  const {fake,repo}=harness();
  const v1=manifestFor("chiba","v1",[["map","old"]]);
  await repo.stageAndCommit(v1,"g1",async()=>bytes("old"));
  fake.failCommit();
  const v2=manifestFor("chiba","v2",[["map","new"]]);
  await assert.rejects(repo.stageAndCommit(v2,"g2",async()=>bytes("new")),e=>e.activeGenerationPreserved);
  assert.equal((await repo.getStatus("chiba")).activeGeneration,"g1");
});

test("expired staging lease can be superseded; active package remains protected",async()=>{
  let clock=1000;
  const fake=makeIndexedDB();
  const repoA=Store.createRepository({indexedDB:fake.indexedDB,IDBKeyRange:fakeKeyRange,crypto:webcrypto,dbName:"lease-expiry",ownerId:"A",now:()=>clock,leaseMs:3000});
  const repoB=Store.createRepository({indexedDB:fake.indexedDB,IDBKeyRange:fakeKeyRange,crypto:webcrypto,dbName:"lease-expiry",ownerId:"B",now:()=>clock,leaseMs:3000});
  const old=manifestFor("chiba","old",[["map","old"]]);
  await repoA.stageAndCommit(old,"old-gen",async()=>bytes("old"));
  const next=manifestFor("chiba","new",[["map","new"]]);
  await assert.rejects(repoA.stageAndCommit(next,"lost-gen",async()=>{throw new Error("abandoned");}));
  clock=5000;
  await repoB.stageAndCommit(next,"new-gen",async()=>bytes("new"));
  assert.equal((await repoB.getStatus("chiba")).activeGeneration,"new-gen");
  assert.equal(new TextDecoder().decode((await repoB.readMember("chiba","old-gen","map")).bytes),"old");
});

test("cleanup refuses active or currently leased generations",async()=>{
  const {repo}=harness();
  const m=manifestFor("chiba","v1",[["map","map-data"]]);
  await repo.stageAndCommit(m,"g1",async()=>bytes("map-data"));
  await assert.rejects(repo.removeStaging("chiba","g1"),/active/);
  assert.equal((await repo.getStatus("chiba")).activeGeneration,"g1");
});

test("active lease prevents cleanup of its incomplete generation",async()=>{
  const fake=makeIndexedDB(),range={only:value=>({value})};
  const repoA=Store.createRepository({indexedDB:fake.indexedDB,IDBKeyRange:range,crypto:webcrypto,dbName:"live-cleanup",ownerId:"A",now:()=>1000,leaseMs:8000});
  const repoB=Store.createRepository({indexedDB:fake.indexedDB,IDBKeyRange:range,crypto:webcrypto,dbName:"live-cleanup",ownerId:"B",now:()=>1000,leaseMs:8000});
  const manifest=manifestFor("chiba","v1",[["map","payload"]]);
  let startResolve,releaseResolve;
  const started=new Promise(resolve=>{startResolve=resolve;});
  const release=new Promise(resolve=>{releaseResolve=resolve;});
  const pending=repoA.stageAndCommit(manifest,"lease-generation",async()=>{
    startResolve();
    await release;
    return bytes("payload");
  });
  await started;
  await assert.rejects(repoB.removeStaging("chiba","lease-generation"),/lease/i);
  releaseResolve();
  await pending;
  assert.equal((await repoA.getStatus("chiba")).activeGeneration,"lease-generation");
});


test("interrupted transfer chunks survive a failed attempt and resume under the same generation",async()=>{
  const {repo}=harness();
  const manifest=manifestFor("chiba","resume-v1",[["map","abcdef"]]);
  await assert.rejects(repo.stageAndCommit(manifest,"resume-gen",async file=>{
    await repo.appendTransferChunk("chiba","resume-gen",file,0,'"etag-v1"',bytes("abc"));
    throw new TypeError("simulated download interruption");
  }),error=>error.activeGenerationPreserved);
  const saved=await repo.getTransfer("chiba","resume-gen","map");
  assert.equal(saved.state.offset,3);
  assert.equal(saved.state.etag,'"etag-v1"');
  const result=await repo.stageAndCommit(manifest,"resume-gen",async file=>{
    const transfer=await repo.getTransfer("chiba","resume-gen",file.key);
    assert.equal(transfer.state.offset,3);
    await repo.appendTransferChunk("chiba","resume-gen",file,3,'"etag-v1"',bytes("def"));
    return {
      __naviDownloadResult:true,
      payload:bytes("abcdef"),
      afterPersist:()=>repo.clearTransfer("chiba","resume-gen",file.key)
    };
  });
  assert.equal(result.activeGeneration,"resume-gen");
  assert.equal((await repo.getTransfer("chiba","resume-gen","map")).state,null);
  assert.equal(new TextDecoder().decode((await repo.readMember("chiba","resume-gen","map")).bytes),"abcdef");
});

test("cleanup removes only expired abandoned staging and its transfer chunks",async()=>{
  const {repo,setClock}=harness();
  const active=manifestFor("chiba","v1",[["map","active"]]);
  await repo.stageAndCommit(active,"active-gen",async()=>bytes("active"));
  const abandoned=manifestFor("chiba","v2",[["map","abcdef"]]);
  await assert.rejects(repo.stageAndCommit(abandoned,"abandoned-gen",async file=>{
    await repo.appendTransferChunk("chiba","abandoned-gen",file,0,'"etag-old"',bytes("abc"));
    throw new Error("offline during second half");
  }));
  assert.equal((await repo.getTransfer("chiba","abandoned-gen","map")).state.offset,3);
  setClock(100000);
  const result=await repo.cleanupAbandonedStaging({olderThanMs:10000,limit:10});
  assert.deepEqual(result.removed,[{region:"chiba",generation:"abandoned-gen"}]);
  assert.equal((await repo.getStatus("chiba")).activeGeneration,"active-gen");
  assert.equal((await repo.getTransfer("chiba","abandoned-gen","map")).state,null);
  assert.equal((await repo.listGeneration("chiba","abandoned-gen")).length,0);
  assert.equal((await repo.listGeneration("chiba","active-gen")).length,1);
});

test("cleanup skips a staging generation protected by a live lease",async()=>{
  const {repo}=harness();
  const manifest=manifestFor("chiba","v1",[["map","payload"]]);
  let startedResolve,releaseResolve;
  const started=new Promise(resolve=>{startedResolve=resolve;});
  const release=new Promise(resolve=>{releaseResolve=resolve;});
  const pending=repo.stageAndCommit(manifest,"live-gen",async()=>{
    startedResolve();
    await release;
    return bytes("payload");
  });
  await started;
  const result=await repo.cleanupAbandonedStaging({olderThanMs:0});
  assert.equal(result.count,0);
  assert.ok(await repo.readGeneration("chiba","live-gen"));
  releaseResolve();
  await pending;
  assert.equal((await repo.getStatus("chiba")).activeGeneration,"live-gen");
});

test("a completed staged file is reused after interruption instead of downloaded again",async()=>{
  const {repo}=harness({fault:(phase,info)=>{if(phase==="after-write"&&info.key==="map")throw new Error("simulated close after durable file write");}});
  const manifest=manifestFor("chiba","v1",[["map","already-downloaded"]]);
  await assert.rejects(repo.stageAndCommit(manifest,"reuse-gen",async file=>{
    return bytes("already-downloaded");
  }));
  let downloaderCalls=0;
  await repo.stageAndCommit(manifest,"reuse-gen",async()=>{downloaderCalls++;return bytes("already-downloaded");});
  assert.equal(downloaderCalls,0);
  assert.equal((await repo.getStatus("chiba")).activeGeneration,"reuse-gen");
});


test("HTTP ETag range downloader resumes using IndexedDB chunks across failed attempts",async()=>{
  const {repo}=harness();
  const manifest=manifestFor("chiba","resume-http-v1",[["map","abcdef"]]);
  let calls=0;
  const fetch=async(url,init)=>{
    calls++;
    if(calls===1){
      let sent=false;
      return {
        status:200,
        headers:new Headers({ETag:'"http-v1"'}),
        body:new ReadableStream({
          pull(controller){
            if(!sent){sent=true;controller.enqueue(bytes("abc"));}
            else controller.error(new TypeError("simulated radio loss"));
          }
        })
      };
    }
    assert.equal(init.headers.Range,"bytes=3-");
    assert.equal(init.headers["If-Range"],'"http-v1"');
    return {
      status:206,
      headers:new Headers({ETag:'"http-v1"',"Content-Range":"bytes 3-5/6"}),
      body:new ReadableStream({start(controller){controller.enqueue(bytes("def"));controller.close();}})
    };
  };
  const fetcher=Resume.createResumableFetcher({fetch,repository:repo,crypto:webcrypto});
  await assert.rejects(repo.stageAndCommit(manifest,"http-resume-gen",file=>
    fetcher.fetchFile(file,{region:"chiba",generation:"http-resume-gen",url:"https://maps.example/chiba/map.bin"})
  ),/radio loss/);
  assert.equal((await repo.getTransfer("chiba","http-resume-gen","map")).state.offset,3);
  await repo.stageAndCommit(manifest,"http-resume-gen",file=>
    fetcher.fetchFile(file,{region:"chiba",generation:"http-resume-gen",url:"https://maps.example/chiba/map.bin"})
  );
  assert.equal(calls,2);
  assert.equal((await repo.getStatus("chiba")).activeGeneration,"http-resume-gen");
  assert.equal((await repo.getTransfer("chiba","http-resume-gen","map")).state,null);
  assert.equal(new TextDecoder().decode((await repo.readMember("chiba","http-resume-gen","map")).bytes),"abcdef");
});
