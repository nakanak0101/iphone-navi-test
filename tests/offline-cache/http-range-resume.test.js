import assert from "node:assert/strict";
import test from "node:test";
import {createHash,webcrypto} from "node:crypto";
import Resume from "../../experiments/offline-cache/http-range-resume.js";

const encoder=new TextEncoder();
const bytes=value=>encoder.encode(value);
const hash=value=>createHash("sha256").update(value).digest("hex");
const fileFor=value=>({key:"map.bin",size:bytes(value).length,sha256:hash(value)});
function response(status,headers,bodyParts){
  const chunks=(bodyParts||[]).map(part=>bytes(part));
  const stream=new ReadableStream({
    start(controller){for(const chunk of chunks)controller.enqueue(chunk);controller.close();}
  });
  return {status,headers:new Headers(headers||{}),body:stream};
}
function memoryRepository(){
  const states=new Map(),chunks=new Map();
  const id=(region,generation,key)=>[region,generation,key].join("|");
  return {
    states,chunks,
    async getTransfer(region,generation,key){
      const transferId=id(region,generation,key);
      const state=states.get(transferId)||null;
      const values=[...(chunks.get(transferId)||[])].sort((a,b)=>a.offset-b.offset);
      return {state:state&&structuredClone(state),chunks:values.map(v=>({offset:v.offset,bytes:v.bytes.slice()}))};
    },
    async appendTransferChunk(region,generation,file,offset,etag,chunk){
      const transferId=id(region,generation,file.key);
      const state=states.get(transferId);
      const current=state?state.offset:0;
      if(offset!==current)throw new Error("transfer offset mismatch");
      if(state&&(state.etag!==etag||state.expectedSize!==file.size))throw new Error("transfer validator mismatch");
      const copy=chunk.slice();
      const rows=chunks.get(transferId)||[];
      rows.push({offset,bytes:copy});chunks.set(transferId,rows);
      states.set(transferId,{etag,expectedSize:file.size,offset:current+copy.byteLength,updatedAt:Date.now()});
    },
    async readTransfer(region,generation,key){
      const transferId=id(region,generation,key);
      const rows=[...(chunks.get(transferId)||[])].sort((a,b)=>a.offset-b.offset);
      return new Blob(rows.map(row=>row.bytes));
    },
    async clearTransfer(region,generation,key){
      const transferId=id(region,generation,key);states.delete(transferId);chunks.delete(transferId);
    }
  };
}

test("strong ETag and exact Content-Range are required for range append",()=>{
  const ok=Resume.classifyResponse(response(206,{"ETag":'"v1"',"Content-Range":"bytes 4-9/10"},[]),{offset:4,expectedSize:10,expectedETag:'"v1"'});
  assert.equal(ok.action,"append");
  assert.deepEqual(ok.range,{start:4,end:9,total:10,length:6});
  assert.equal(Resume.isStrongETag('W/"weak"'),false);
  assert.equal(Resume.parseContentRange("bytes 4-9/*"),null);
  assert.equal(Resume.classifyResponse(response(206,{"ETag":'W/"weak"',"Content-Range":"bytes 4-9/10"},[]),{offset:4,expectedSize:10,expectedETag:'"v1"'}).action,"restart");
});

test("partial transfer resumes from committed byte offset after interrupted body",async()=>{
  const repository=memoryRepository();
  const source="abcdef",file=fileFor(source),calls=[];
  let count=0;
  const fetch=async(url,init)=>{
    calls.push(init.headers);
    count++;
    if(count===1){
      let sent=false;
      return {status:200,headers:new Headers({ETag:'"v1"'}),body:new ReadableStream({
        pull(controller){
          if(!sent){sent=true;controller.enqueue(bytes("abc"));}
          else controller.error(new TypeError("simulated connection drop"));
        }
      })};
    }
    assert.equal(init.headers.Range,"bytes=3-");
    assert.equal(init.headers["If-Range"],'"v1"');
    return response(206,{ETag:'"v1"',"Content-Range":"bytes 3-5/6"},["def"]);
  };
  const fetcher=Resume.createResumableFetcher({fetch,repository,crypto:webcrypto});
  await assert.rejects(fetcher.fetchFile(file,{region:"chiba",generation:"g1",url:"https://maps.example/map.bin"}),/connection drop/);
  const saved=await repository.getTransfer("chiba","g1",file.key);
  assert.equal(saved.state.offset,3);
  const result=await fetcher.fetchFile(file,{region:"chiba",generation:"g1",url:"https://maps.example/map.bin"});
  assert.equal(new TextDecoder().decode(await result.payload.arrayBuffer()),source);
  await result.afterPersist();
  assert.equal((await repository.getTransfer("chiba","g1",file.key)).state,null);
  assert.equal(calls.length,2);
});

test("server returning 200 to If-Range replaces partial bytes instead of appending",async()=>{
  const repository=memoryRepository(),file=fileFor("abcdef");
  await repository.appendTransferChunk("chiba","g1",file,0,'"old"',bytes("ab"));
  let request;
  const fetcher=Resume.createResumableFetcher({repository,crypto:webcrypto,fetch:async(url,init)=>{
    request=init;
    return response(200,{ETag:'"new"'},["abcdef"]);
  }});
  const result=await fetcher.fetchFile(file,{region:"chiba",generation:"g1",url:"https://maps.example/map.bin"});
  assert.equal(request.headers.Range,"bytes=2-");
  assert.equal(new TextDecoder().decode(await result.payload.arrayBuffer()),"abcdef");
  assert.equal((await repository.getTransfer("chiba","g1",file.key)).state.offset,6);
});

test("changed ETag on 206 clears partial and performs a clean full GET",async()=>{
  const repository=memoryRepository(),file=fileFor("abcdef");
  await repository.appendTransferChunk("chiba","g1",file,0,'"old"',bytes("ab"));
  const calls=[];
  const fetcher=Resume.createResumableFetcher({repository,crypto:webcrypto,fetch:async(url,init)=>{
    calls.push(init.headers);
    if(calls.length===1)return response(206,{ETag:'"changed"',"Content-Range":"bytes 2-5/6"},["cdef"]);
    return response(200,{ETag:'"changed"'},["abcdef"]);
  }});
  const result=await fetcher.fetchFile(file,{region:"chiba",generation:"g1",url:"https://maps.example/map.bin"});
  assert.equal(calls[0]["If-Range"],'"old"');
  assert.equal(calls[1].Range,undefined);
  assert.equal(new TextDecoder().decode(await result.payload.arrayBuffer()),"abcdef");
});

test("416 range response resets partial state and retries full",async()=>{
  const repository=memoryRepository(),file=fileFor("abcdef");
  await repository.appendTransferChunk("chiba","g1",file,0,'"v1"',bytes("ab"));
  let calls=0;
  const fetcher=Resume.createResumableFetcher({repository,crypto:webcrypto,fetch:async()=>{
    calls++;
    return calls===1?response(416,{},[]):response(200,{ETag:'"v2"'},["abcdef"]);
  }});
  const result=await fetcher.fetchFile(file,{region:"chiba",generation:"g1",url:"https://maps.example/map.bin"});
  assert.equal(calls,2);
  assert.equal(new TextDecoder().decode(await result.payload.arrayBuffer()),"abcdef");
});

test("malformed Content-Range and compressed range responses are never appended",()=>{
  assert.equal(Resume.classifyResponse(response(206,{ETag:'"v1"',"Content-Range":"bytes 2-5/7"},[]),{offset:3,expectedSize:6,expectedETag:'"v1"'}).action,"restart");
  assert.equal(Resume.classifyResponse(response(206,{ETag:'"v1"',"Content-Range":"bytes 3-5/6","Content-Encoding":"gzip"},[]),{offset:3,expectedSize:6,expectedETag:'"v1"'}).action,"restart");
});

test("download rejects wrong final size or digest and clears partial bytes",async()=>{
  const repository=memoryRepository(),file={key:"map.bin",size:6,sha256:hash("different")};
  const fetcher=Resume.createResumableFetcher({repository,crypto:webcrypto,fetch:async()=>response(200,{ETag:'"v1"'},["abcdef"])});
  await assert.rejects(fetcher.fetchFile(file,{region:"chiba",generation:"g1",url:"https://maps.example/map.bin"}),/SHA-256/);
  assert.equal((await repository.getTransfer("chiba","g1",file.key)).state,null);
});

test("weak ETag full download is accepted but never marked resumable",async()=>{
  const repository=memoryRepository(),file=fileFor("abcdef");
  const fetcher=Resume.createResumableFetcher({repository,crypto:webcrypto,fetch:async()=>response(200,{ETag:'W/"weak"'},["abcdef"])});
  const result=await fetcher.fetchFile(file,{region:"chiba",generation:"g1",url:"https://maps.example/map.bin"});
  assert.equal(new TextDecoder().decode(result.payload),"abcdef");
  assert.equal((await repository.getTransfer("chiba","g1",file.key)).state,null);
});


test("invalid continuation range falls back to a clean full response",async()=>{
  const repository=memoryRepository(),file=fileFor("abcdef");
  const calls=[];
  const fetcher=Resume.createResumableFetcher({repository,crypto:webcrypto,fetch:async(url,init)=>{
    calls.push(init.headers);
    if(calls.length===1)return response(206,{ETag:'"v1"',"Content-Range":"bytes 0-1/6"},["ab"]);
    if(calls.length===2)return response(416,{},[]);
    return response(200,{ETag:'"v2"'},["abcdef"]);
  }});
  const result=await fetcher.fetchFile(file,{region:"chiba",generation:"g1",url:"https://maps.example/map.bin"});
  assert.equal(calls.length,3);
  assert.equal(calls[1].Range,"bytes=2-");
  assert.equal(calls[2].Range,undefined);
  assert.equal(new TextDecoder().decode(await result.payload.arrayBuffer()),"abcdef");
});


test("non-resumable full download periodically renews its update lease",async()=>{
  const repository=memoryRepository(),file=fileFor("abcdef");
  let checkpoints=0;
  const fetcher=Resume.createResumableFetcher({
    repository,crypto:webcrypto,
    fetch:async()=>response(200,{ETag:'W/"weak"'},["ab","cd","ef"])
  });
  const result=await fetcher.fetchFile(file,{
    region:"chiba",generation:"g1",url:"https://maps.example/map.bin",
    checkpoint:async()=>{checkpoints++;}
  });
  assert.equal(new TextDecoder().decode(result.payload),"abcdef");
  assert.equal(checkpoints,3);
});
