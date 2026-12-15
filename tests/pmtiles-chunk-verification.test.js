"use strict";
const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const { webcrypto } = require("node:crypto");
const sourcePath = process.argv[2];
if (!sourcePath) throw new Error("Usage: node pmtiles-chunk-verification.test.js <data-manager.js>");

const window = { __NAVI_TEST__: true };
const context = { window, crypto: webcrypto, Blob, DOMException, Math, Number, String, Object, Array, Set, Map, Error, URL };
vm.createContext(context);
vm.runInContext(fs.readFileSync(sourcePath, "utf8"), context, { filename: sourcePath });
const verify = window.__NAVI_PM_CHUNK_VERIFY__;
assert.equal(typeof verify, "function", "actual data-manager verifier test hook is present");

async function sha256(bytes) {
  const digest = await webcrypto.subtle.digest("SHA-256", bytes);
  return [...new Uint8Array(digest)].map(x => x.toString(16).padStart(2, "0")).join("");
}

async function main() {
  const chunkBytes = 65536;
  const bytes = new Uint8Array(chunkBytes * 2 + 19);
  for (let i = 0; i < bytes.length; i++) bytes[i] = (i * 13 + 7) & 255;
  const hashes = [];
  for (let start = 0; start < bytes.length; start += chunkBytes) {
    hashes.push(await sha256(bytes.slice(start, Math.min(bytes.length, start + chunkBytes))));
  }

  let largestSliceBytes = 0;
  class AuditedBlob extends Blob {
    slice(start, end, type) {
      const chunk = super.slice(start, end, type);
      largestSliceBytes = Math.max(largestSliceBytes, chunk.size);
      return chunk;
    }
  }

  const file = { name: "chiba.pmtiles", bytes: bytes.length, sha256ChunkBytes: chunkBytes, sha256Chunks: hashes };
  const progress = [];
  assert.equal(await verify(new AuditedBlob([bytes]), file, { aborted: false }, p => progress.push(p)), true);
  assert.deepEqual(progress.map(x => x.verifiedChunks), [1, 2, 3]);
  assert(largestSliceBytes <= chunkBytes, "verifier slice must never exceed the configured chunk size");

  const corrupted = bytes.slice();
  corrupted[chunkBytes + 10] ^= 0xff;
  await assert.rejects(verify(new AuditedBlob([corrupted]), file, { aborted: false }), /分割SHA-256検証に失敗/);
  await assert.rejects(verify(new AuditedBlob([bytes]), { ...file, sha256Chunks: hashes.slice(0, 2) }, { aborted: false }), /分割SHA-256一覧が不正/);
  await assert.rejects(verify(new AuditedBlob([bytes]), { ...file, sha256ChunkBytes: 16777217 }, { aborted: false }), /分割SHA-256情報が不正/);
  await assert.rejects(verify(new AuditedBlob([bytes]), file, { aborted: true }), /aborted/);

  console.log(JSON.stringify({ pass: true, chunkBytes, verifiedChunks: hashes.length, largestSliceBytes }));
}

main().catch(error => { console.error(error); process.exitCode = 1; });
