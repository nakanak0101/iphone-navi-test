import assert from "node:assert/strict";
import testFn from "node:test";
import { createHash, webcrypto } from "node:crypto";
import PMTilesExperiment from "../../experiments/offline-cache/pmtiles-range-experiment.js";

const sha = bytes => createHash("sha256").update(bytes).digest("hex");

function encodeVarint(value) {
  let n = BigInt(value);
  const out = [];
  while (n >= 128n) {
    out.push(Number(n & 127n) | 128);
    n >>= 7n;
  }
  out.push(Number(n));
  return out;
}
function directory(entries) {
  const out = [];
  out.push(...encodeVarint(entries.length));
  for (const e of entries) out.push(...encodeVarint(e.id));
  for (const e of entries) out.push(...encodeVarint(e.runLength));
  for (const e of entries) out.push(...encodeVarint(e.length));
  let last = 0;
  for (const e of entries) {
    out.push(...encodeVarint(e.offset === last ? 0 : e.offset + 1));
    last = e.offset;
  }
  return new Uint8Array(out);
}
function fixtureArchive() {
  const header = new Uint8Array(127);
  const view = new DataView(header.buffer);
  header.set([80,77,84,105,108,101,115,3], 0);
  view.setUint16(8, 1, true);
  view.setUint16(10, 1, true);
  view.setUint8(12, 1);
  view.setUint8(13, 1);
  view.setUint8(14, 1);
  view.setUint8(15, 1);
  view.setUint8(16, 0);
  view.setUint8(17, 0);
  view.setUint8(18, 0);
  view.setUint8(19, 0);
  // Root directory follows the 127-byte header; metadata follows the root.
  const root = directory([{id:0,runLength:1,length:4,offset:0}]);
  const metadata = new TextEncoder().encode("{}");
  const tile = new Uint8Array([1,2,3,4]);
  const rootOffset = 127;
  const metadataOffset = rootOffset + root.length;
  const tileOffset = metadataOffset + metadata.length;
  const set64 = (offset, value) => view.setBigUint64(offset, BigInt(value), true);
  set64(8, rootOffset); set64(16, root.length);
  set64(24, metadataOffset); set64(32, metadata.length);
  set64(40, 0); set64(48, 0);
  set64(56, metadataOffset + metadata.length); set64(64, tile.length);
  set64(72, 1); set64(80, 1);
  view.setUint8(88, 1);
  view.setUint8(89, 1);
  view.setUint8(90, 1);
  view.setUint8(91, 1);
  view.setUint8(92, 0);
  view.setUint8(93, 0);
  view.setInt32(94, -1800000000, true);
  view.setInt32(98, -850000000, true);
  view.setInt32(102, 1800000000, true);
  view.setInt32(106, 850000000, true);
  // Tile offset is encoded by the directory fixture's offset field.
  const rootWithTile = directory([{id:0,runLength:1,length:tile.length,offset:0}]);
  const archive = new Uint8Array(header.length + rootWithTile.length + metadata.length + tile.length);
  archive.set(header, 0);
  archive.set(rootWithTile, rootOffset);
  archive.set(metadata, metadataOffset);
  archive.set(tile, metadataOffset + metadata.length);
  // Rewrite root length because its varint representation can differ by the payload size only.
  view.setBigUint64(16, BigInt(rootWithTile.length), true);
  return archive;
}

testFn("PMTiles v3 parser validates header length, magic and bounded ranges", () => {
  const archive = fixtureArchive();
  const header = PMTilesExperiment.parseHeader(archive.slice(0,127), archive.length);
  assert.equal(header.version, 3);
  assert.equal(header.rootDirectoryOffset, 127);
  assert.equal(header.rootDirectoryLength > 0, true);
  assert.throws(() => PMTilesExperiment.parseHeader(archive.slice(0,126), archive.length), /127/);
  const bad = archive.slice(0,127); bad[0] = 0;
  assert.throws(() => PMTilesExperiment.parseHeader(bad, archive.length), /magic/);
});

testFn("PMTiles root directory parser resolves one tile's data range", () => {
  const archive = fixtureArchive();
  const header = PMTilesExperiment.parseHeader(archive.slice(0,127), archive.length);
  const bytes = archive.slice(header.rootDirectoryOffset, header.rootDirectoryOffset + header.rootDirectoryLength);
  const entries = PMTilesExperiment.parseDirectory(bytes);
  assert.equal(entries.length, 1);
  assert.equal(entries[0].runLength, 1);
  assert.equal(entries[0].length, 4);
  const tileRange = PMTilesExperiment.resolveDirectoryEntry(entries[0], header);
  assert.equal(tileRange.kind, "tile");
  assert.equal(tileRange.range.length, 4);
  assert.equal(tileRange.range.start, header.tileDataOffset);
});

testFn("range response rejects incorrect Content-Range and representation", () => {
  assert.equal(PMTilesExperiment.classifyRangeResponse({
    status:206, headers:{ "content-range":"bytes 0-126/500", etag:'"v1"', "content-encoding":"identity" }
  }, {start:0,length:127,total:500,etag:'"v1"'}).ok, true);
  for (const headers of [
    {"content-range":"bytes 1-127/500",etag:'"v1"'},
    {"content-range":"bytes 0-126/501",etag:'"v1"'},
    {"content-range":"bytes 0-126/500",etag:'W/"v1"'},
    {"content-range":"bytes 0-126/500",etag:'"v1"',"content-encoding":"gzip"}
  ]) {
    assert.equal(PMTilesExperiment.classifyRangeResponse({status:206,headers},{start:0,length:127,total:500}).ok,false);
  }
});

testFn("deterministic range loader returns only requested slices with archive digest identity", async () => {
  const archive = fixtureArchive();
  const etag = '"fixture-v1"';
  const fetch = async (_url, {headers}) => {
    const match = /^bytes=(\d+)-(\d+)$/.exec(headers.Range);
    const start = Number(match[1]), end = Number(match[2]);
    const body = archive.slice(start, end + 1);
    return {
      status:206,
      headers:{ "content-range":`bytes ${start}-${end}/${archive.length}`,etag,"content-encoding":"identity" },
      arrayBuffer:async()=>body.buffer.slice(body.byteOffset,body.byteOffset+body.byteLength)
    };
  };
  const loader = PMTilesExperiment.createRangeReader({fetch,crypto:webcrypto});
  const result = await loader.read("fixture.pmtiles",{start:0,length:127,total:archive.length,etag,archiveSha256:sha(archive)});
  assert.deepEqual(Array.from(result.bytes),Array.from(archive.slice(0,127)));
  assert.equal(result.bytes.byteLength,127);
  assert.equal(result.cacheKey,`${sha(archive)}:0:127`);
});
