"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const appDir = process.argv[2];
if (!appDir) throw new Error("Usage: node installed-asset-integrity.test.js <app-dir>");

function makeDb(seed) {
  const records = new Map(seed || []);
  const counters = { reads: 0, keyOnlyReads: 0, payloadReads: 0, activeBlobReads: 0, maxConcurrentBlobReads: 0, writes: 0, deletes: 0 };
  const db = {
    transaction(storeName, mode = "readonly") {
      assert.equal(storeName, "assets");
      const tx = { error: null, oncomplete: null, onerror: null, onabort: null };
      let pending = 0, completionQueued = false, completed = false, aborted = false, blobTransaction = false;
      const releaseBlobTransaction = () => { if (blobTransaction) { blobTransaction = false; counters.activeBlobReads--; } };
      tx.abort = () => { if (completed || aborted) return; aborted = true; releaseBlobTransaction(); tx.onabort?.(); };
      const scheduleComplete = () => {
        if (pending !== 0 || completionQueued || completed) return;
        completionQueued = true;
        setTimeout(() => {
          completionQueued = false;
          if (pending !== 0 || completed) return;
          completed = true;
          releaseBlobTransaction();
          tx.oncomplete?.();
        }, 0);
      };
      const store = {
        get(key) {
          pending++;
          counters.reads++;
          if (records.get(key) instanceof Blob && !blobTransaction) {
            blobTransaction = true;
            counters.activeBlobReads++;
            counters.maxConcurrentBlobReads = Math.max(counters.maxConcurrentBlobReads, counters.activeBlobReads);
          }
          const req = {};
          setTimeout(() => {
            if (aborted) return;
            req.result = records.get(key);
            if (req.result instanceof Blob || key.includes(":chunk:")) counters.payloadReads++;
            req.onsuccess?.();
            pending--;
            scheduleComplete();
          }, 0);
          return req;
        },
        getKey(key) {
          pending++;
          counters.keyOnlyReads++;
          const req = {};
          setTimeout(() => {
            if (aborted) return;
            req.result = records.has(key) ? key : undefined;
            req.onsuccess?.();
            pending--;
            scheduleComplete();
          }, 0);
          return req;
        },
        put(value, key) {
          assert.equal(mode, "readwrite", "inspection must never write");
          counters.writes++;
          records.set(key, value);
        },
        delete(key) {
          assert.equal(mode, "readwrite", "inspection must never delete");
          counters.deletes++;
          records.delete(key);
        }
      };
      tx.objectStore = () => store;
      return tx;
    }
  };
  return { db, records, counters };
}

function loadManager(database, catalog) {
  const requestOpen = () => {
    const request = {};
    setTimeout(() => {
      request.result = database.db;
      request.onsuccess?.();
    }, 0);
    return request;
  };
  const context = {
    window: {},
    indexedDB: { open: requestOpen },
    navigator: {},
    location: { href: "https://navi.test/", origin: "https://navi.test" },
    URL, Blob, File: class {}, AbortController, DOMException,
    Uint8Array, ArrayBuffer, Number, Object, Array, Set, Map, Promise, Math, Date,
    crypto: { subtle: { async digest() { return new ArrayBuffer(32); } } },
    fetch: async () => ({ ok: !!catalog, status: catalog ? 200 : 503, json: async () => catalog }),
    console, setTimeout, clearTimeout
  };
  vm.createContext(context);
  vm.runInContext(fs.readFileSync(appDir + "/js/data-manager.js", "utf8"), context, {
    filename: "js/data-manager.js"
  });
  return context.window.NaviDataManager;
}

(async () => {
  const region = "chiba", version = "r169";
  const blobKey = "region:chiba:r169:1:routing";
  const tileKey = "region:chiba:r169:2:tiles";
  const blob = new Blob(["verified-route-data"], { type: "application/gzip" });
  const tileBytes = 65537, chunkBytes = 65536;
  const pmRecord = {
    kind: "pmtiles-chunks", name: "chiba.pmtiles", type: "application/vnd.pmtiles",
    region, version, bytes: tileBytes, chunkBytes, chunkCount: 2, storedBytes: tileBytes,
    sha256Chunks: ["a".repeat(64), "b".repeat(64)]
  };
  const manifest = {
    region, version, installedAt: 1,
    files: [blobKey, tileKey],
    assets: { routing: blobKey, tiles: tileKey }
  };
  const seed = [
    ["region:chiba:manifest", manifest],
    [blobKey, blob],
    [blobKey + ":meta", { name: "chiba-routing.json.gz", region, version }],
    [tileKey, pmRecord],
    [tileKey + ":meta", { name: "chiba.pmtiles", region, version, kind: "pmtiles-chunks" }],
    [tileKey + ":chunk:0", new Uint8Array(65536).buffer],
    [tileKey + ":chunk:1", new Uint8Array([7]).buffer]
  ];
  const database = makeDb(seed);
  const catalog = { regions: { chiba: { version, files: [
    { key: "routing", name: "chiba-routing.json.gz", bytes: blob.size },
    { key: "tiles", name: "chiba.pmtiles", bytes: tileBytes }
  ] } } };
  const manager = loadManager(database, catalog);

  let result = await manager.inspectInstalled(region);
  assert.equal(result.status, "complete");
  assert.equal(result.presentFiles, 2);
  assert.equal(result.expectedFiles, 2);
  assert.equal((await manager.installed(region)).version, version);
  // Legacy normal-Blob metadata has no byte/hash fields and must remain compatible.
  assert.equal(database.records.get(blobKey + ":meta").bytes, undefined);

  // A missing ordinary Blob changes the status to partial and blocks installed() autoload.
  database.records.delete(blobKey);
  result = await manager.inspectInstalled(region);
  assert.equal(result.status, "partial");
  assert.equal(result.presentFiles, 1);
  assert.equal(result.missingCount, 1);
  assert.equal(await manager.installed(region), null);
  // Routing data is partial, but the intact PMTiles map must remain available for Safe Mode.
  const mapOnlySource = await manager.getPMTilesSource(region, "tiles");
  assert.ok(mapOnlySource);
  assert.equal(typeof mapOnlySource.getBytes, "function");

  // Restore Blob and remove one PMTiles chunk: key-only presence must catch the partial archive.
  database.records.set(blobKey, blob);
  database.records.delete(tileKey + ":chunk:1");
  result = await manager.inspectInstalled(region);
  assert.equal(result.status, "partial");
  assert.equal(result.presentFiles, 1);
  assert.equal(result.missingCount, 1);
  assert.equal(await manager.getPMTilesSource(region, "tiles"), null,
    "map-only mode must not initialize if a PMTiles chunk is missing");

  // Malformed stored byte metadata must not be reported as complete.
  database.records.set(tileKey + ":chunk:1", new Uint8Array([7]).buffer);
  database.records.set(blobKey + ":meta", { name: "chiba-routing.json.gz", region, version, bytes: "invalid" });
  result = await manager.inspectInstalled(region);
  assert.equal(result.status, "partial");

  // A malformed PMTiles hash table or a mismatched stored identity is partial.
  database.records.set(blobKey + ":meta", { name: "chiba-routing.json.gz", region, version });
  database.records.set(tileKey, { ...pmRecord, sha256Chunks: ["bad", "b".repeat(64)] });
  result = await manager.inspectInstalled(region);
  assert.equal(result.status, "partial");
  database.records.set(tileKey, pmRecord);
  database.records.set(tileKey, { ...pmRecord, region: "other" });
  result = await manager.inspectInstalled(region);
  assert.equal(result.status, "partial");
  database.records.set(tileKey, pmRecord);

  // Corrupt metadata with an oversized chunk count fails before enumerating chunk keys.
  const keyReadsBeforeOversizedIndex = database.counters.keyOnlyReads;
  const oversizedBytes = 65536 * 100001;
  database.records.set(tileKey, {
    ...pmRecord,
    bytes: oversizedBytes,
    chunkCount: 100001,
    storedBytes: oversizedBytes,
    sha256Chunks: []
  });
  result = await manager.inspectInstalled(region);
  assert.equal(result.status, "partial");
  assert.equal(database.counters.keyOnlyReads - keyReadsBeforeOversizedIndex, 2,
    "only the two asset root keys may be checked; corrupt chunk count must not trigger per-chunk requests");
  database.records.set(tileKey, pmRecord);

  // A missing manifest is distinct from an incomplete manifest.
  database.records.delete("region:chiba:manifest");
  result = await manager.inspectInstalled(region);
  assert.equal(result.status, "missing");

  assert.equal(database.counters.payloadReads, 0, "inspection must not materialize Blob or PMTiles chunk payloads");
  assert.ok(database.counters.keyOnlyReads > 0, "inspection must use key-only existence checks");
  assert.equal(database.counters.writes, 0, "inspection must never mutate IndexedDB");
  assert.equal(database.counters.deletes, 0, "inspection must never delete saved assets");

  // Restore the complete manifest/Blob fixture after the preceding missing-manifest test.
  database.records.set("region:chiba:manifest", manifest);
  database.records.set(blobKey, blob);

  // User-invoked deep inspection compares the stored Blob.size to legacy catalog bytes sequentially.
  let progress = [];
  let deep = await manager.verifyStoredAssetSizes(region, { onProgress: item => progress.push(item) });
  assert.equal(deep.status, "complete");
  assert.equal(deep.checkedCount, 2);
  assert.equal(deep.verifiedCount, 2);
  assert.deepEqual(progress.map(item => item.index), [1, 1, 2, 2]);
  assert.equal(database.counters.maxConcurrentBlobReads, 1, "only one stored Blob may be materialized at a time");

  // A truncated Blob is caught even though its manifest and key are still present.
  database.records.set(blobKey, new Blob(["short"], { type: "application/gzip" }));
  deep = await manager.verifyStoredAssetSizes(region);
  assert.equal(deep.status, "mismatch");
  assert.equal(deep.mismatchCount, 1);
  assert.equal(deep.mismatches[0].name, "chiba-routing.json.gz");
  assert.equal(deep.mismatches[0].expectedBytes, blob.size);
  assert.ok(deep.mismatches[0].actualBytes < blob.size);
  assert.equal(database.counters.activeBlobReads, 0);
  assert.equal(database.counters.maxConcurrentBlobReads, 1);

  // A stale catalog version is never used as a size reference for a legacy record.
  catalog.regions.chiba.version = "newer-version";
  deep = await manager.verifyStoredAssetSizes(region);
  assert.equal(deep.status, "unverifiable");
  assert.equal(deep.unverifiableCount, 1);
  catalog.regions.chiba.version = version;

  // Cancellation after the first asset stops before reading the next Blob.
  const controller = new AbortController();
  let cancelProgress = [];
  await assert.rejects(manager.verifyStoredAssetSizes(region, {
    signal: controller.signal,
    onProgress(item) {
      cancelProgress.push(item);
      if (item.index === 2 && item.phase === "checking") controller.abort();
    }
  }), error => error && error.name === "AbortError");
  assert.deepEqual(cancelProgress.map(item => item.index), [1, 1, 2]);
  assert.equal(database.counters.activeBlobReads, 0);
  assert.equal(database.counters.maxConcurrentBlobReads, 1);
  assert.equal(database.counters.writes, 0);
  assert.equal(database.counters.deletes, 0);
  console.log("PASS: complete/partial/missing preflight, PMTiles key checks, legacy size fallback, sequential deep Blob-size verification, size mismatch detection, version-safe fallback, cancellation and read-only storage");

})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
