"use strict";
const assert = require("node:assert/strict");
const { webcrypto } = require("node:crypto");
const vm = require("node:vm");
const fs = require("node:fs");

const sourcePath = process.argv[2];
if (!sourcePath) throw new Error("Usage: node pmtiles-atomic-rollback.test.js <data-manager.js>");
const window = { __NAVI_TEST__: true };
const context = { window, crypto: webcrypto, DOMException, Uint8Array, ArrayBuffer,
  Number, Math, String, Object, Array, Set, Map, Error, URL, Promise };
vm.createContext(context);
vm.runInContext(fs.readFileSync(sourcePath, "utf8"), context, { filename: sourcePath });
const api = window.__NAVI_PM_STREAM_TEST__;
assert.equal(typeof api?.putPMTilesChunk, "function", "actual IndexedDB chunk writer test hook");

function clone(value) {
  if (value instanceof Uint8Array) return value.slice();
  if (value && typeof value === "object") return structuredClone(value);
  return value;
}

// A minimal transaction model: writes are staged and become visible only when
// oncomplete fires. Abort/error discards the entire transaction, matching IDB
// transaction atomicity rather than mutating a Map from objectStore.put().
function makeTransactionalDatabase(seed = {}) {
  const committed = new Map(Object.entries(seed).map(([k,v]) => [k, clone(v)]));
  const transactions = [];
  let failMode = null;
  const db = {
    transaction(storeName, mode) {
      const writes = new Map();
      const deletes = new Set();
      const tx = { error: null, oncomplete: null, onerror: null, onabort: null };
      const store = {
        put(value, key) { writes.set(String(key), clone(value)); deletes.delete(String(key)); },
        delete(key) { deletes.add(String(key)); writes.delete(String(key)); }
      };
      tx.objectStore = () => store;
      tx.abort = () => finish("abort");
      const finish = outcome => {
        if (outcome === "complete") {
          for (const key of deletes) committed.delete(key);
          for (const [key,value] of writes) committed.set(key,value);
          queueMicrotask(() => tx.oncomplete?.());
        } else {
          tx.error = failMode?.error || new DOMException("Quota exceeded", "QuotaExceededError");
          queueMicrotask(() => {
            if (outcome === "error") tx.onerror?.();
            tx.onabort?.();
          });
        }
      };
      tx._finish = finish;
      transactions.push(tx);
      queueMicrotask(() => {
        if (failMode) {
          const mode = failMode.mode;
          failMode = null;
          finish(mode);
        } else finish("complete");
      });
      return tx;
    }
  };
  return {
    db,
    committed,
    transactions,
    open: async () => db,
    failNext(mode, error) { failMode = { mode, error }; },
    snapshot() { return new Map([...committed].map(([k,v]) => [k, clone(v)])); }
  };
}

const metadata = {
  name: "chiba.pmtiles", type: "application/vnd.pmtiles", region: "chiba", version: "v2",
  bytes: 8, sha256ChunkBytes: 65536, sha256Chunks: ["a".repeat(64)], stageCreatedAt: 123
};
const oldManifest = { version: "v1", files: ["region:chiba:v1:pmtiles"] };
const oldAsset = { kind: "pmtiles-chunks", chunkCount: 1, bytes: 4, version: "v1" };
const seed = {
  "region:chiba:manifest": oldManifest,
  "region:chiba:v1:pmtiles": oldAsset,
  "region:chiba:v1:pmtiles:chunk:0": new Uint8Array([1,2,3,4]),
  "region:chiba:v1:pmtiles:meta": { version: "v1" }
};

async function expectFailure(mode, label) {
  const store = makeTransactionalDatabase(seed);
  store.failNext(mode, new DOMException("Quota exceeded", "QuotaExceededError"));
  const before = store.snapshot();
  await assert.rejects(
    api.putPMTilesChunk("region:chiba:stage:v2", 0, new Uint8Array([9,8,7,6]),
      metadata, 8, store.open),
    /Quota|保存に失敗|aborted/i,
    label + " must reject the write promise"
  );
  assert.deepEqual([...store.committed.keys()].sort(), [...before.keys()].sort(),
    label + " must not publish any staged key");
  for (const [key,value] of before) {
    const actual = store.committed.get(key);
    if (value instanceof Uint8Array) assert.deepEqual([...actual], [...value], label + " must preserve old chunk bytes");
    else assert.deepEqual(actual, value, label + " must preserve prior manifest/metadata");
  }
  assert.equal(store.committed.has("region:chiba:stage:v2"), false,
    label + " must not leave partial stage metadata");
  assert.equal(store.committed.has("region:chiba:stage:v2:chunk:0"), false,
    label + " must not leave partial stage bytes");
}

async function main() {
  await expectFailure("abort", "transaction abort");
  await expectFailure("error", "transaction error/quota failure");

  const success = makeTransactionalDatabase(seed);
  const chunk = new Uint8Array([4,3,2,1]);
  await api.putPMTilesChunk("region:chiba:stage:v2", 0, chunk, metadata, 8, success.open);
  assert.equal(success.committed.get("region:chiba:manifest").version, "v1",
    "writing a staged chunk must not switch the currently installed generation");
  assert.deepEqual([...success.committed.get("region:chiba:stage:v2:chunk:0")], [4,3,2,1]);
  assert.equal(success.committed.get("region:chiba:stage:v2").storedBytes, 8);
  assert.equal(success.committed.get("region:chiba:stage:v2").chunkCount, 1);

  console.log(JSON.stringify({
    pass: true,
    transactionCases: ["abort", "error/quota", "successful-stage-does-not-switch-manifest"],
    previousGenerationPreserved: true,
    productionChanges: false,
    note: "transaction-double contract only; physical Safari quota and IndexedDB durability remain unverified"
  }));
}

main().catch(error => { console.error(error); process.exitCode = 1; });
