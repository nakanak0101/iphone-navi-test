#!/usr/bin/env node
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const {createHash,webcrypto}=require("node:crypto");

const sourcePath=process.argv[2];
assert.ok(sourcePath,"usage: node data-manager-download-faults.test.js <patched-data-manager.js>");
const source=fs.readFileSync(sourcePath,"utf8");
const oldManifest={region:"chiba",version:"v1",files:["old-asset"],assets:{"poi":"old-asset"}};
const payloads=[
  {key:"poi",name:"poi.json.gz",text:"poi-payload"},
  {key:"addresses",name:"addresses.json.gz",text:"address-payload"}
];

function sha(text){return createHash("sha256").update(text).digest("hex");}
function makeHarness(options={}){
  const data=new Map();
  data.set("region:chiba:manifest",JSON.parse(JSON.stringify(oldManifest)));
  data.set("old-asset",new Blob(["old"]));
  data.set("old-asset:meta",{version:"v1"});
  let assetPutFailed=false,manifestPutFailed=false,fileFetchCount=0;
  const files=payloads.map((p,index)=>({
    key:p.key,name:p.name,url:"./"+p.name,bytes:Buffer.byteLength(p.text),type:"application/gzip",
    sha256:options.badHashFor===p.key?"0".repeat(64):sha(p.text)
  }));
  const catalog={regions:{chiba:{region:"chiba",version:"v2",status:"ready",files}}};

  const db={
    objectStoreNames:{contains:()=>true},
    transaction(_store,_mode){
      const actions=[];
      const tx={error:null,objectStore(){return {
        get(key){const req={};actions.push({kind:"get",key,req});return req;},
        put(value,key){actions.push({kind:"put",value,key});},
        delete(key){actions.push({kind:"delete",key});}
      };}};
      setTimeout(()=>{
        const pending=[];
        try{
          for(let i=0;i<actions.length;i++){
            const action=actions[i];
            if(action.kind==="get"){
              action.req.result=data.get(action.key);
              if(action.req.onsuccess)action.req.onsuccess({target:action.req});
            }else if(action.kind==="put"){
              if(options.failAssetPutFor && !assetPutFailed &&
                 String(action.key).startsWith("region:chiba:v2:") &&
                 !String(action.key).endsWith(":meta") &&
                 action.value instanceof Blob && action.value.size>0 &&
                 options.failAssetPutFor===payloads[Math.min(fileFetchCount-1,1)].key){
                assetPutFailed=true;throw new Error("injected IndexedDB asset write failure");
              }
              if(options.failManifestCommit && !manifestPutFailed && action.key==="region:chiba:manifest" &&
                 action.value?.version==="v2"){
                manifestPutFailed=true;throw new Error("injected manifest commit failure");
              }
              pending.push(action);
            }else pending.push(action);
          }
          for(const action of pending){
            if(action.kind==="put")data.set(action.key,action.value);
            else if(action.kind==="delete")data.delete(action.key);
          }
          if(tx.oncomplete)tx.oncomplete();
        }catch(error){
          tx.error=error;
          if(tx.onerror)tx.onerror({target:tx});
          if(tx.onabort)tx.onabort({target:tx});
        }
      },0);
      return tx;
    }
  };

  const indexedDB={open(){
    const req={};
    queueMicrotask(()=>{req.result=db;if(req.onsuccess)req.onsuccess({target:req});});
    return req;
  }};
  const fetch=async(url)=>{
    if(url==="./data/catalog.json")return {ok:true,json:async()=>catalog};
    const index=payloads.findIndex(p=>url==="./"+p.name);
    if(index<0)return {ok:false,status:404};
    fileFetchCount++;
    if(options.failFetchAt===index+1)return {ok:false,status:503,headers:{get:()=>null}};
    let text=payloads[index].text;
    if(options.badSizeFor===payloads[index].key)text=text.slice(0,-2);
    return {
      ok:true,status:200,headers:{get:()=>null},
      blob:async()=>new Blob([text],{type:"application/gzip"})
    };
  };
  const sandbox={
    window:{},indexedDB,fetch,Blob,URL,DOMException,AbortController,
    crypto:webcrypto,location:{href:"https://example.test/index.html",origin:"https://example.test"},
    navigator:{storage:{estimate:async()=>({quota:100000000,usage:0})}},
    console:{debug(){},warn(){},error(){}}
  };
  vm.runInNewContext(source,sandbox,{filename:"data-manager.js"});
  return {api:sandbox.window.NaviDataManager,data};
}
function assertOldGenerationRetained(data){
  assert.deepEqual(data.get("region:chiba:manifest"),oldManifest,"old manifest must remain active");
  assert.ok(data.has("old-asset"),"old asset must not be removed on failed update");
  for(const key of data.keys())assert.ok(!String(key).startsWith("region:chiba:v2:"),"partial new generation must be cleaned");
}
async function rejectCase(name,options){
  const h=makeHarness(options);
  await assert.rejects(h.api.download("chiba"),undefined,name);
  assertOldGenerationRetained(h.data);
}
(async()=>{
  {
    const h=makeHarness();
    const result=await h.api.download("chiba");
    assert.equal(result.files,2);
    assert.equal(h.data.get("region:chiba:manifest").version,"v2");
    assert.ok(!h.data.has("old-asset"),"old generation is removed only after commit");
    assert.equal([...h.data.keys()].filter(k=>String(k).startsWith("region:chiba:v2:")&&!String(k).endsWith(":meta")).length,2);
  }
  await rejectCase("fetch failure",{failFetchAt:2});
  await rejectCase("size mismatch",{badSizeFor:"poi"});
  await rejectCase("SHA-256 mismatch",{badHashFor:"poi"});
  await rejectCase("IndexedDB asset write failure",{failAssetPutFor:"addresses"});
  await rejectCase("manifest commit failure",{failManifestCommit:true});
  console.log("PASS: download success and fetch/size/hash/asset-IDB/manifest failure rollback contracts");
})().catch(error=>{console.error(error);process.exitCode=1;});
