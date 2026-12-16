"use strict";
const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const { webcrypto } = require("node:crypto");
const { Blob, File } = require("node:buffer");
const sourcePath = process.argv[2];
if (!sourcePath) throw new Error("Usage: node pmtiles-streaming.test.js <data-manager.js>");

const window = { __NAVI_TEST__: true };
const context = { window, crypto: webcrypto, DOMException, Uint8Array, ArrayBuffer, Blob, File,
  TextDecoder, TextEncoder, Number, Math, String, Object, Array, Set, Map, Error, URL, Promise };
vm.createContext(context);
vm.runInContext(fs.readFileSync(sourcePath, "utf8"), context, { filename: sourcePath });
const api = window.__NAVI_PM_STREAM_TEST__;
assert.equal(typeof api?.streamPMTilesResponse, "function", "streaming test hook exists");
assert.equal(typeof api?.putPMTilesChunk, "function", "IndexedDB chunk writer test hook exists");
assert.equal(typeof api?.createChunkedPMTilesSource, "function", "chunked PMTiles source test hook exists");
assert.equal(typeof api?.createPMTilesSourceFromRecord, "function", "stored PMTiles compatibility resolver test hook exists");

async function digest(bytes) {
  const hash = await webcrypto.subtle.digest("SHA-256", bytes);
  return [...new Uint8Array(hash)].map(b => b.toString(16).padStart(2, "0")).join("");
}

function responseFromPieces(pieces) {
  return new Response(new ReadableStream({
    start(controller) {
      for (const piece of pieces) controller.enqueue(piece);
      controller.close();
    }
  }));
}

function createStorageResilienceHarness(seed=new Map()){
  const records=new Map(seed);
  const openDatabase=async()=>({
    transaction(){
      const tx={objectStore(){return {
        getAllKeys(){
          const request={};
          queueMicrotask(()=>{request.result=[...records.keys()];request.onsuccess?.();});
          return request;
        },
        delete(key){records.delete(key);},
        put(value,key){records.set(key,value instanceof Uint8Array?value.slice():value);}
      };}};
      queueMicrotask(()=>tx.oncomplete?.());
      return tx;
    }
  });
  return {records,openDatabase};
}

async function main() {
  const chunkBytes = 65536;
  const bytes = new Uint8Array(chunkBytes * 2 + 37);
  for (let i = 0; i < bytes.length; i++) bytes[i] = (i * 29 + 17) & 255;
  const hashes = [];
  for (let start = 0; start < bytes.length; start += chunkBytes) {
    hashes.push(await digest(bytes.slice(start, Math.min(bytes.length, start + chunkBytes))));
  }
  const file = { name: "chiba.pmtiles", type: "application/vnd.pmtiles", region: "chiba",
    version: "test-v1", bytes: bytes.length, sha256ChunkBytes: chunkBytes, sha256Chunks: hashes };
  // IndexedDB transaction double: persist values by key, then reopen the source
  // using only the stored records, as a page reload would.
  const records = new Map();
  const fakeDatabase = {
    transaction() {
      const tx = {
        objectStore() {
          return {
            put(value, key) {
              const saved = value instanceof Uint8Array ? value.slice() :
                (value && Array.isArray(value.sha256Chunks) ? { ...value, sha256Chunks: [...value.sha256Chunks] } : value);
              records.set(key, saved);
            }
          };
        }
      };
      queueMicrotask(() => tx.oncomplete?.());
      return tx;
    }
  };
  const openFakeDatabase = async () => fakeDatabase;
  const progress = [];
  const writeChunk = (key, index, chunk, metadata, storedBytes) =>
    api.putPMTilesChunk(key, index, chunk, metadata, storedBytes, openFakeDatabase);
  const pieces = [bytes.slice(0, 11111), bytes.slice(11111, 90000), bytes.slice(90000, 120000), bytes.slice(120000)];
  const result = await api.streamPMTilesResponse(responseFromPieces(pieces), file, "stage-key", 0, bytes.length,
    { aborted: false }, p => progress.push(p), writeChunk);
  assert.equal(result.bytes, bytes.length);
  assert.equal(result.chunks, 3);
  assert.equal(records.get("stage-key").chunkCount, 3);
  assert.equal(records.get("stage-key").storedBytes, bytes.length);
  assert.equal(progress.length, 3);
  assert.equal(progress.at(-1).percent, 100);

  const storedRecord = records.get("stage-key");
  assert.equal(storedRecord.kind, "pmtiles-chunks");
  assert.equal(storedRecord.chunkCount, 3);
  assert.equal(records.get("stage-key:chunk:0") instanceof Uint8Array, true);
  assert.equal(records.get("stage-key:meta").kind, "pmtiles-chunks");
  const source = api.createPMTilesSourceFromRecord("chiba", "stage-key", storedRecord, async key => records.get(key));
  assert(source, "a newly loaded page must rebuild a range source from persisted chunk metadata");
  assert.match(source.getKey(), /^navi-idb-/);
  const rangeStart = chunkBytes - 13;
  const rangeLength = 101;
  const range = await source.getBytes(rangeStart, rangeLength);
  assert.deepEqual(Buffer.from(range.data), Buffer.from(bytes.slice(rangeStart, rangeStart + rangeLength)),
    "range reads spanning chunk boundaries must be byte-exact");
  const header = await source.getBytes(0, 16384);
  assert.deepEqual(Buffer.from(header.data), Buffer.from(bytes.slice(0, 16384)));

  const corrupted = bytes.slice();
  corrupted[chunkBytes + 5] ^= 0xff;
  const corruptStored = new Map();
  await assert.rejects(api.streamPMTilesResponse(responseFromPieces([corrupted]), file, "bad-key", 0, bytes.length,
    { aborted: false }, () => {}, async (key, index, chunk) => corruptStored.set(index, chunk)), /分割SHA-256検証に失敗/);
  assert.equal(corruptStored.size, 1, "the corrupted chunk must never be staged");

  await assert.rejects(api.streamPMTilesResponse(responseFromPieces([bytes.slice(0, -1)]), file, "short-key", 0, bytes.length,
    { aborted: false }, () => {}, async () => {}), /サイズ検証に失敗/);
  await assert.rejects(api.streamPMTilesResponse(responseFromPieces([bytes]), file, "abort-key", 0, bytes.length,
    { aborted: true }, () => {}, async () => {}), /aborted/);
  await assert.rejects(source.getBytes(bytes.length - 2, 4), /読み出し範囲が不正/);
  await assert.rejects(api.createChunkedPMTilesSource("broken", { kind: "pmtiles-chunks", bytes: 65537,
    chunkBytes: 65536, chunkCount: 2, sha256Chunks: ["0".repeat(64),"0".repeat(64)] }, async () => null).getBytes(0, 2),
    /チャンクを読み出せません/);

  // A storage/quota failure after one committed chunk must clean up the partial stage.
  {
    const h=createStorageResilienceHarness();
    const writeChunk=async(key,index,chunk,metadata,storedBytes)=>{
      if(index===1)throw new Error("simulated IndexedDB quota failure");
      h.records.set(key+":chunk:"+index,chunk.slice());
      h.records.set(key,{kind:"pmtiles-chunks",bytes:metadata.bytes,chunkBytes:metadata.sha256ChunkBytes,
        chunkCount:index+1,storedBytes,createdAt:Date.now(),sha256Chunks:metadata.sha256Chunks});
      h.records.set(key+":meta",{kind:"pmtiles-chunks"});
    };
    await assert.rejects(api.streamPMTilesResponse(responseFromPieces([bytes]),file,"quota-stage",0,bytes.length,
      {aborted:false},()=>{},writeChunk),/simulated IndexedDB quota failure/);
    assert.equal(h.records.has("quota-stage:chunk:0"),true,"first chunk is committed before the simulated storage failure");
    await api.deleteKeys(["quota-stage"],h.openDatabase);
    assert.equal([...h.records.keys()].some(key=>key==="quota-stage"||key.startsWith("quota-stage:chunk:")||key==="quota-stage:meta"),false,
      "failed storage stage and all partial chunks must be removed");
  }

  // Expired interrupted transfers are removed without deleting live installed data.
  {
    const staleAt=Date.now()-2*86400000;
    const seed=new Map([
      ["region:chiba:partial",{kind:"pmtiles-chunks",bytes:chunkBytes*3,chunkBytes,chunkCount:Number.MAX_SAFE_INTEGER,
        storedBytes:chunkBytes*2,createdAt:staleAt,sha256Chunks:hashes}],
      ["region:chiba:partial:chunk:0",bytes.slice(0,chunkBytes)],
      ["region:chiba:partial:chunk:1",bytes.slice(chunkBytes,chunkBytes*2)],
      ["region:chiba:partial:chunk:99",new Uint8Array([1,2,3])],
      ["region:chiba:partial:meta",{kind:"pmtiles-chunks"}],
      ["region:chiba:installed",{kind:"pmtiles-chunks",bytes:bytes.length,chunkBytes,chunkCount:3,
        storedBytes:bytes.length,createdAt:staleAt,sha256Chunks:hashes}],
      ["region:chiba:installed:chunk:0",bytes.slice(0,chunkBytes)],
      ["region:chiba:installed:chunk:1",bytes.slice(chunkBytes,chunkBytes*2)],
      ["region:chiba:installed:chunk:2",bytes.slice(chunkBytes*2)],
      ["region:chiba:installed:meta",{kind:"pmtiles-chunks"}]
    ]);
    const h=createStorageResilienceHarness(seed);
    const count=await api.cleanupAbandonedPMTilesStages(86400000,h.openDatabase,
      async region=>region==="chiba"?{files:["region:chiba:installed"]}:null,
      async keys=>api.deleteKeys(keys,h.openDatabase),
      async key=>h.records.get(key));
    assert.equal(count,1);
    for(const suffix of ["",":chunk:0",":chunk:1",":chunk:99",":meta"])
      assert.equal(h.records.has("region:chiba:partial"+suffix),false);
    assert.equal(h.records.has("region:chiba:installed"),true);
    assert.equal(h.records.has("region:chiba:installed:chunk:0"),true);
    assert.equal(h.records.has("region:chiba:installed:chunk:2"),true);
  }

  // Missing/corrupted persisted chunks fail closed instead of returning partial bytes.
  {
    const missing=api.createChunkedPMTilesSource("stage-key",records.get("stage-key"),
      async key=>key.endsWith(":chunk:1")?null:records.get(key));
    await assert.rejects(missing.getBytes(chunkBytes+2,16),/チャンクを読み出せません/);
    const changed=records.get("stage-key:chunk:1").slice();
    changed[9]^=0xff;
    const corrupt=api.createChunkedPMTilesSource("stage-key",records.get("stage-key"),
      async key=>key.endsWith(":chunk:1")?changed:records.get(key));
    await assert.rejects(corrupt.getBytes(chunkBytes+2,16),/保存済みPMTilesチャンクのSHA-256検証に失敗/);
  }

  // Pre-streaming installs stored the archive itself as a Blob. Preserve that
  // read path through the legacy PMTiles FileSource adapter.
  let legacyFileSource = null;
  window.pmtiles = {
    FileSource: class FileSource {
      constructor(file) { this.file = file; legacyFileSource = this; }
    }
  };
  const legacyBlob = new Blob([bytes], { type: "application/vnd.pmtiles" });
  const legacySource = api.createPMTilesSourceFromRecord("chiba", "legacy-key", legacyBlob);
  assert.strictEqual(legacySource, legacyFileSource);
  assert(legacySource.file instanceof File);
  assert.equal(legacySource.file.name, "chiba.pmtiles");
  assert.equal(legacySource.file.size, bytes.length);
  assert.equal(legacySource.file.type, "application/vnd.pmtiles");
  delete window.pmtiles;

  let actualArchive = null;
  if (process.argv[3]) {
    const archivePath = process.argv[3];
    const vendorPath = process.argv[4];
    if (!vendorPath) throw new Error("When supplying a real PMTiles archive, also supply vendor/pmtiles.js");
    const stat = fs.statSync(archivePath);
    const crypto = require("node:crypto");
    let catalogEntry = null;
    if (process.argv[5]) {
      const catalog = JSON.parse(fs.readFileSync(process.argv[5], "utf8"));
      const files = catalog?.regions?.chiba?.files;
      if (!Array.isArray(files)) throw new Error("Chiba catalog files array is missing");
      catalogEntry = files.find(file => file.name === "chiba.pmtiles" || file.key === "chiba");
      if (!catalogEntry) throw new Error("Chiba PMTiles entry is missing from catalog");
      if (!Number.isSafeInteger(catalogEntry.sha256ChunkBytes) || !Array.isArray(catalogEntry.sha256Chunks) ||
          !/^[a-f0-9]{64}$/i.test(catalogEntry.sha256 || "")) {
        throw new Error("Chiba catalog PMTiles integrity metadata is incomplete");
      }
      assert.equal(catalogEntry.bytes, stat.size, "catalog PMTiles byte count must match the built archive");
    }
    const actualChunkBytes = catalogEntry?.sha256ChunkBytes || 4 * 1024 * 1024;
    const actualHashes = [];
    const fullHash = crypto.createHash("sha256");
    const actualFd = fs.openSync(archivePath, "r");
    try {
      for (let start = 0; start < stat.size; start += actualChunkBytes) {
        const size = Math.min(actualChunkBytes, stat.size - start);
        const part = Buffer.alloc(size);
        const read = fs.readSync(actualFd, part, 0, size, start);
        if (read !== size) throw new Error("short PMTiles chunk while computing fixture hashes");
        fullHash.update(part);
        actualHashes.push(crypto.createHash("sha256").update(part).digest("hex"));
      }
    } finally { fs.closeSync(actualFd); }
    const actualFullHash = fullHash.digest("hex");
    if (catalogEntry) {
      assert.equal(catalogEntry.sha256ChunkBytes, actualChunkBytes);
      assert.equal(catalogEntry.sha256Chunks.length, actualHashes.length, "catalog chunk count must match actual archive");
      assert.deepEqual(actualHashes, catalogEntry.sha256Chunks, "actual Chiba PMTiles chunks must match catalog SHA-256 values");
      assert.equal(actualFullHash, catalogEntry.sha256.toLowerCase(), "actual Chiba PMTiles must match catalog full SHA-256");
    }
    const actualRecord = { kind: "pmtiles-chunks", bytes: stat.size,
      chunkBytes: actualChunkBytes, chunkCount: Math.ceil(stat.size / actualChunkBytes), sha256Chunks: actualHashes };
    const actualSource = api.createChunkedPMTilesSource("actual-chiba", actualRecord, async key => {
      const match = key.match(/:chunk:(\d+)$/);
      if (!match) throw new Error("Unexpected chunk key: " + key);
      const index = Number(match[1]);
      const start = index * actualChunkBytes;
      const size = Math.min(actualChunkBytes, stat.size - start);
      const buffer = Buffer.alloc(size);
      const fd = fs.openSync(archivePath, "r");
      try {
        const read = fs.readSync(fd, buffer, 0, size, start);
        if (read !== size) throw new Error("short PMTiles fixture read");
      } finally { fs.closeSync(fd); }
      return new Uint8Array(buffer);
    });
    vm.runInContext(fs.readFileSync(vendorPath, "utf8"), context, { filename: vendorPath });
    const library = context.pmtiles;
    assert.equal(typeof library?.PMTiles, "function", "vendored PMTiles library loaded in the test context");
    const archive = new library.PMTiles(actualSource);
    const headerData = await archive.getHeader();
    assert.equal(headerData.specVersion, 3, "the real Chiba PMTiles archive must parse through the custom IndexedDB range source");
    assert(headerData.numTileEntries > 0, "the real Chiba PMTiles header must report tile entries");
    const metadata = await archive.getMetadata();
    const metadataLayerIds = Array.isArray(metadata?.vector_layers) ? metadata.vector_layers.map(layer => layer.id) : [];
    assert(metadataLayerIds.includes("roads"), "the real Chiba PMTiles metadata must expose the roads layer");
    const tileZoom = Math.min(12, headerData.maxZoom);
    const tileCount = 2 ** tileZoom;
    const centerX = Math.floor((headerData.centerLon + 180) / 360 * tileCount);
    const centerLatRad = headerData.centerLat * Math.PI / 180;
    const centerY = Math.floor((1 - Math.asinh(Math.tan(centerLatRad)) / Math.PI) / 2 * tileCount);
    const centerTile = await archive.getZxy(tileZoom, centerX, centerY);
    assert(centerTile && centerTile.data && centerTile.data.byteLength > 0,
      "the real Chiba center tile must be readable through the chunked range source");
    actualArchive = { specVersion: headerData.specVersion, numTileEntries: headerData.numTileEntries,
      minZoom: headerData.minZoom, maxZoom: headerData.maxZoom, metadataLayerIds,
      centerTile: { z: tileZoom, x: centerX, y: centerY, bytes: centerTile.data.byteLength },
      catalogIntegrityVerified: Boolean(catalogEntry), catalogFullSha256: catalogEntry ? actualFullHash : null };
  }

  console.log(JSON.stringify({ pass: true, bytes: bytes.length, chunkBytes, chunks: result.chunks,
    rangeReadBytes: rangeLength, maxStagedChunkBytes: chunkBytes, actualArchive }));
}

main().catch(error => { console.error(error); process.exitCode = 1; });
