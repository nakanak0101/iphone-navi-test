import assert from "node:assert/strict";
import testFn from "node:test";
import { IDBFactory } from "fake-indexeddb";
import RangeSource from "../../experiments/offline-cache/pmtiles-indexeddb-source.js";

const bytes = (start,length) => Uint8Array.from({length},(_,index)=>(start+index)&255);
const dbName = () => "pmtiles-range-test-"+Math.random().toString(16).slice(2);

testFn("IndexedDB range source persists exact archive byte ranges and serves them offline",async()=>{
  const indexedDB=new IDBFactory(),name=dbName(),archiveKey="sha256:"+"a".repeat(64);
  const onlineCalls=[];
  const onlineSource={
    getKey:()=>"fixture-online",
    async getBytes(offset,length){
      onlineCalls.push([offset,length]);
      const payload=bytes(offset,length);
      return {data:payload.buffer.slice(payload.byteOffset,payload.byteOffset+payload.byteLength),etag:'"archive-v1"'};
    }
  };
  const online=RangeSource.createIndexedDBRangeSource({indexedDB,dbName:name,archiveKey,onlineSource});
  const first=await online.getBytes(127,43,undefined,'"archive-v1"');
  assert.deepEqual([...new Uint8Array(first.data)],[...bytes(127,43)]);
  assert.deepEqual(onlineCalls,[[127,43]]);
  assert.equal(online.stats().bytesFromOnline,43);
  assert.equal(online.stats().idbHits,0);
  await online.close();

  const offline=RangeSource.createIndexedDBRangeSource({indexedDB,dbName:name,archiveKey});
  const second=await offline.getBytes(127,43,undefined,'"archive-v1"');
  assert.deepEqual([...new Uint8Array(second.data)],[...new Uint8Array(first.data)]);
  assert.equal(offline.stats().idbHits,1);
  assert.equal(offline.stats().bytesFromIDB,43);
  await assert.rejects(offline.getBytes(500,12),error=>error.code==="OFFLINE_RANGE_MISS");
  await offline.close();
});

testFn("range cache is isolated by immutable archive identity",async()=>{
  const indexedDB=new IDBFactory(),name=dbName(),calls=[];
  const onlineSource={async getBytes(offset,length){
    calls.push([offset,length]);
    const payload=bytes(offset,length);
    return {data:payload.buffer.slice(payload.byteOffset,payload.byteOffset+payload.byteLength)};
  }};
  const a=RangeSource.createIndexedDBRangeSource({indexedDB,dbName:name,archiveKey:"sha256:"+"1".repeat(64),onlineSource});
  await a.getBytes(0,8);
  await a.close();
  const b=RangeSource.createIndexedDBRangeSource({indexedDB,dbName:name,archiveKey:"sha256:"+"2".repeat(64)});
  await assert.rejects(b.getBytes(0,8),error=>error.code==="OFFLINE_RANGE_MISS");
  await b.close();
});

testFn("range source rejects incorrect byte lengths and mismatched ETags",async()=>{
  const indexedDB=new IDBFactory(),name=dbName();
  const wrongLength=RangeSource.createIndexedDBRangeSource({indexedDB,dbName:name,archiveKey:"sha256:"+"3".repeat(64),onlineSource:{
    async getBytes(){return {data:new ArrayBuffer(2),etag:'"v1"'};}
  }});
  await assert.rejects(wrongLength.getBytes(0,3),error=>error.code==="RANGE_LENGTH_MISMATCH");
  await wrongLength.close();

  const wrongTag=RangeSource.createIndexedDBRangeSource({indexedDB,dbName:name+"-etag",archiveKey:"sha256:"+"4".repeat(64),onlineSource:{
    async getBytes(){return {data:new ArrayBuffer(3),etag:'"v2"'};}
  }});
  await assert.rejects(wrongTag.getBytes(0,3,undefined,'"v1"'),error=>error.code==="ETAG_MISMATCH");
  await wrongTag.close();
});

testFn("cached range with a requested ETag requires an exact stored ETag match",async()=>{
  const indexedDB=new IDBFactory(),name=dbName(),archiveKey="sha256:"+"e".repeat(64);
  const onlineSource={async getBytes(offset,length){
    const payload=bytes(offset,length);
    return {data:payload.buffer.slice(payload.byteOffset,payload.byteOffset+payload.byteLength),etag:'"v1"'};
  }};
  const online=RangeSource.createIndexedDBRangeSource({indexedDB,dbName:name,archiveKey,onlineSource});
  await online.getBytes(0,16);
  await online.close();

  const offline=RangeSource.createIndexedDBRangeSource({indexedDB,dbName:name,archiveKey});
  await assert.rejects(
    offline.getBytes(0,16,undefined,'"v2"'),
    error=>error.code==="OFFLINE_RANGE_MISS"
  );
  await offline.close();
});

testFn("PMTiles protocol key is the MapLibre URL key while ranges remain isolated by archive identity",async()=>{
  const indexedDB=new IDBFactory(),name=dbName();
  const archiveKey="sha256:"+"a".repeat(64);
  const onlineSource={async getBytes(offset,length){
    const payload=bytes(offset,length);
    return {data:payload.buffer.slice(payload.byteOffset,payload.byteOffset+payload.byteLength),etag:'"archive-v1"'};
  }};
  const source=RangeSource.createIndexedDBRangeSource({
    indexedDB,dbName:name,archiveKey,protocolKey:"chiba.pmtiles",onlineSource
  });
  assert.equal(source.getKey(),"chiba.pmtiles");
  const first=await source.getBytes(0,12);
  await source.close();

  const offline=RangeSource.createIndexedDBRangeSource({
    indexedDB,dbName:name,archiveKey,protocolKey:"chiba.pmtiles"
  });
  assert.equal(offline.getKey(),"chiba.pmtiles");
  const second=await offline.getBytes(0,12);
  assert.deepEqual([...new Uint8Array(second.data)],[...new Uint8Array(first.data)]);
  assert.equal(offline.stats().idbHits,1);
  await offline.close();
});
