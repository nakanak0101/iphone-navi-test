"use strict";
const fs = require("node:fs");
const assert = require("node:assert/strict");
const { inspectPMTilesTransferBoundary } = require("../tools/inspect_pmtiles_transfer_boundary");

const sourcePath = process.argv[2];
if (!sourcePath) throw new Error("Usage: node pmtiles-transfer-boundary.test.js <data-manager.js>");
const source = fs.readFileSync(sourcePath, "utf8");
const report = inspectPMTilesTransferBoundary(source);

assert.equal(report.hasChunkVerifier, true, "current candidate should contain chunk verifier");
assert.equal(report.readsBlobSlices, true, "chunk verifier should read bounded Blob slices");
assert.equal(report.stillBuffersFetchResponse, true,
  "current known path buffers fetch response into Blob before chunk verification");
assert.equal(report.wholeResponseBlobRetained, true,
  "do not describe this candidate as end-to-end streaming");
assert.equal(report.streamingToIndexedDBProven, false,
  "no direct response-stream-to-IndexedDB path has been proven");

console.log(JSON.stringify({ pass: true, ...report }));
