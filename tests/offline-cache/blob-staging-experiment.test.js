import assert from "node:assert/strict";
import test from "node:test";
import { createHash, webcrypto } from "node:crypto";
import BlobExperiment from "../../experiments/offline-cache/blob-staging-experiment.js";

const hash = bytes => createHash("sha256").update(bytes).digest("hex");

test("Blob experiment reports retained Blob bytes without eager ArrayBuffer materialization",()=>{
  const blob=new Blob([new Uint8Array(3*1024*1024)]);
  assert.deepEqual(BlobExperiment.measurePayload(blob),{
    kind:"blob",byteLength:3*1024*1024,materializesArrayBuffer:false
  });
});

test("Blob experiment verifies a multi-chunk read and reports its full-buffer digest limitation",async()=>{
  const bytes=new Uint8Array(5*1024*1024+123);
  for(let i=0;i<bytes.length;i++)bytes[i]=(i*31+7)&255;
  const blob=new Blob([bytes]);
  const report=await BlobExperiment.verifyBlob(blob,hash(bytes),webcrypto,1024*1024);
  assert.equal(report.byteLength,bytes.byteLength);
  assert.equal(report.chunks,6);
  assert.equal(report.largestChunkBytes,1024*1024);
  assert.equal(report.sha256Verified,true);
  assert.equal(report.requiresWholeFileDigestBuffer,true);
  assert.equal(report.peakRetainedChunkBytes,bytes.byteLength);
  assert.equal(report.wholeFileAssemblyBytes,bytes.byteLength);
  assert.match(report.memoryNote,/No production memory-saving claim/);
});

test("Blob experiment rejects wrong digest and unsupported payload types",async()=>{
  const blob=new Blob(["integrity"]);
  await assert.rejects(BlobExperiment.verifyBlob(blob,"0".repeat(64),webcrypto,4),/SHA-256 mismatch/);
  assert.throws(()=>BlobExperiment.measurePayload({size:5}),/Unsupported/);
});
