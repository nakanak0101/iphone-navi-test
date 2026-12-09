import assert from "node:assert/strict";
import testFn from "node:test";
import { createHash, webcrypto } from "node:crypto";
import PMTilesExperiment from "../../experiments/offline-cache/pmtiles-range-experiment.js";

const sha = bytes => createHash("sha256").update(bytes).digest("hex");

const ARCHIVE_SIZE=1024*1024;
const RANGE={start:0,length:127,total:ARCHIVE_SIZE,end:126};
testFn("Range response enforces exact inclusive range length, origin, total, identity encoding and strong ETag",()=>{
  const good={status:206,headers:{"content-range":`bytes 0-126/${ARCHIVE_SIZE}`,etag:'"v1"',"content-encoding":"identity"}};
  assert.equal(PMTilesExperiment.classifyRangeResponse(good,{...RANGE,etag:'"v1"'}).ok,true);
  const bads=[
    {"content-range":`bytes 1-127/${ARCHIVE_SIZE}`,etag:'"v1"'},
    {"content-range":`bytes 0-125/${ARCHIVE_SIZE}`,etag:'"v1"'},
    {"content-range":`bytes 0-126/${ARCHIVE_SIZE+1}`,etag:'"v1"'},
    {"content-range":`bytes 0-126/${ARCHIVE_SIZE}`,etag:'W/"v1"'},
    {"content-range":`bytes 0-126/${archive.length}`,etag:'"v1"',"content-encoding":"gzip"}
  ];
  for(const headers of bads) assert.equal(PMTilesExperiment.classifyRangeResponse({status:206,headers},RANGE).ok,false);
  assert.equal(PMTilesExperiment.classifyRangeResponse({status:200,headers:{}},{start:0,length:127,end:126,total:archive.length}).ok,false);
});

testFn("HTTP range reader validates only requested byte spans",async()=>{
  const etag='"fixture-v1"';
  const payload=new Uint8Array(ARCHIVE_SIZE);
  for(let i=0;i<payload.length;i++)payload[i]=i&255;
  const fetched=[];
  const fetch=async(_url,{headers})=>{
    const m=/^bytes=(\\d+)-(\\d+)$/.exec(headers.Range);
    const start=Number(m[1]),end=Number(m[2]);fetched.push([start,end]);
    const body=payload.slice(start,end+1);
    return {status:206,headers:{"content-range":`bytes ${start}-${end}/${ARCHIVE_SIZE}`,etag,"content-encoding":"identity"},
      arrayBuffer:async()=>body.buffer.slice(body.byteOffset,body.byteOffset+body.byteLength)};
  };
  const reader=PMTilesExperiment.createRangeReader({fetch});
  const digest="a".repeat(64);
  const result=await reader.read("chiba.pmtiles",{...RANGE,etag,archiveSha256:digest});
  assert.equal(result.bytes.byteLength,127);
  assert.deepEqual(fetched,[[0,126]]);
  assert.equal(result.cacheKey,`${digest}:0:126`);
});
