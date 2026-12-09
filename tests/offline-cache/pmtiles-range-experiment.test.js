import assert from "node:assert/strict";
import testFn from "node:test";
import { createHash, webcrypto } from "node:crypto";
import PMTilesExperiment from "../../experiments/offline-cache/pmtiles-range-experiment.js";

const sha = bytes => createHash("sha256").update(bytes).digest("hex");

function encodeVarint(value) {
  let n = BigInt(value);
  const out = [];
  while (n >= 128n) { out.push(Number(n & 127n) | 128n); n >>= 7n; }
  out.push(Number(n));
  return out;
}
function directory(entries) {
  const out = [ ...encodeVarint(entries.length) ];
  for (const e of entries) out.push(...encodeVarint(e.id));
  for (const e of entries) out.push(...encodeVarint(e.runLength));
  for (const e of entries) out.push(...encodeVarint(e.length));
  let last = 0;
  for (const e of entries) { out.push(...encodeVarint(e.offset === last ? 0 : e.offset + 1)); last = e.offset; }
  return new Uint8Array(out);
}
function fixtureArchive() {
  const header = new Uint8Array(127);
  header.set([80,77,84,105,108,101,115,3], 0);
  const view = new DataView(header.buffer);
  view.setUint16(8, 1, true); view.setUint16(10, 1, true);
  const root = directory([{id:0,runLength:1,length:4,offset:0}]);
  const metadata = new TextEncoder().encode("{}");
  const tile = new Uint8Array([1,2,3,4]);
  const rootOffset = 127;
  const metadataOffset = rootOffset + root.length;
  const tileOffset = metadataOffset + metadata.length;
  const set64 = (offset,value) => view.setBigUint64(offset,BigInt(value),true);
  set64(8,rootOffset); set64(16,root.length);
  set64(24,metadataOffset); set64(32,metadata.length);
  set64(40,0); set64(48,0);
  set64(56,tileOffset); set64(64,tile.length);
  set64(72,1); set64(80,1); set64(88,1);
  header[96]=1; header[97]=1; header[98]=1; header[99]=1;
  header[100]=0; header[101]=0;
  view.setInt32(102,-1800000000,true); view.setInt32(106,-850000000,true);
  view.setInt32(110,1800000000,true); view.setInt32(114,850000000,true);
  const archive = new Uint8Array(header.length+root.length+metadata.length+tile.length);
  archive.set(header); archive.set(root,rootOffset); archive.set(metadata,metadataOffset); archive.set(tile,tileOffset);
  return archive;
}
const archive=fixtureArchive();
const header=PMTilesExperiment.parseHeader(archive.slice(0,127),archive.length);
const rootBytes=archive.slice(header.rootDirectoryOffset,header.rootDirectoryOffset+header.rootDirectoryLength);
const rootEntries=PMTilesExperiment.parseDirectory(rootBytes);
const tileRange=PMTilesExperiment.resolveDirectoryEntry(rootEntries[0],header).range;

testFn("PMTiles v3 header and directory offsets are parsed without reading the full archive",()=>{
  assert.equal(header.version,3);
  assert.equal(header.rootDirectoryOffset,127);
  assert.equal(tileRange.start,header.tileDataOffset);
  assert.equal(tileRange.length,4);
  assert.throws(()=>PMTilesExperiment.parseHeader(archive.slice(0,126),archive.length),/127/);
  const bad=archive.slice(0,127);bad[0]=0;
  assert.throws(()=>PMTilesExperiment.parseHeader(bad,archive.length),/magic/);
});

testFn("Range response enforces exact inclusive range length, origin, total, identity encoding and strong ETag",()=>{
  const good={status:206,headers:{"content-range":`bytes 0-126/${archive.length}`,etag:'"v1"',"content-encoding":"identity"}};
  assert.equal(PMTilesExperiment.classifyRangeResponse(good,{start:0,length:127,end:126,total:archive.length,etag:'"v1"'}).ok,true);
  const bads=[
    {"content-range":`bytes 1-127/${archive.length}`,etag:'"v1"'},
    {"content-range":`bytes 0-125/${archive.length}`,etag:'"v1"'},
    {"content-range":`bytes 0-126/${archive.length+1}`,etag:'"v1"'},
    {"content-range":`bytes 0-126/${archive.length}`,etag:'W/"v1"'},
    {"content-range":`bytes 0-126/${archive.length}`,etag:'"v1"',"content-encoding":"gzip"}
  ];
  for(const headers of bads) assert.equal(PMTilesExperiment.classifyRangeResponse({status:206,headers},{start:0,length:127,end:126,total:archive.length}).ok,false);
  assert.equal(PMTilesExperiment.classifyRangeResponse({status:200,headers:{}},{start:0,length:127,end:126,total:archive.length}).ok,false);
});

testFn("HTTP range reader fetches only requested byte spans and keys cache by archive digest",async()=>{
  const etag='"fixture-v1"';
  const fetched=[];
  const fetch=async(_url,{headers})=>{
    const m=/^bytes=(\d+)-(\d+)$/.exec(headers.Range);
    const start=Number(m[1]),end=Number(m[2]);fetched.push([start,end]);
    const body=archive.slice(start,end+1);
    return {status:206,headers:{"content-range":`bytes ${start}-${end}/${archive.length}`,etag,"content-encoding":"identity"},
      arrayBuffer:async()=>body.buffer.slice(body.byteOffset,body.byteOffset+body.byteLength)};
  };
  const reader=PMTilesExperiment.createRangeReader({fetch,crypto:webcrypto});
  const digest=sha(archive);
  const h=await reader.read("chiba.pmtiles",{start:0,length:127,total:archive.length,etag,archiveSha256:digest});
  const r=await reader.read("chiba.pmtiles",{start:header.rootDirectoryOffset,length:header.rootDirectoryLength,total:archive.length,etag,archiveSha256:digest});
  const tile=await reader.read("chiba.pmtiles",{start:tileRange.start,length:tileRange.length,total:archive.length,etag,archiveSha256:digest});
  assert.equal(h.bytes.byteLength,127);
  assert.deepEqual(Array.from(r.bytes),Array.from(rootBytes));
  assert.deepEqual(Array.from(tile.bytes),[1,2,3,4]);
  assert.deepEqual(fetched,[[0,126],[header.rootDirectoryOffset,header.rootDirectoryOffset+header.rootDirectoryLength-1],[tileRange.start,tileRange.end]]);
  assert.equal(h.cacheKey,`${digest}:0:126`);
});
