#!/usr/bin/env node
"use strict";
// Full-data two-pass differential check. The same gzip file is reopened for
// each pass; no edge blocks or final-copy phase are used in the converter.
const fs = require("node:fs");
const zlib = require("node:zlib");
const {
  createV3TwoPassCounter, createV3TwoPassFiller
} = require("../experiments/v3-two-pass-converter.js");

const [gzipPath, csrPath, manifestPath] = process.argv.slice(2);
if (!gzipPath || !csrPath || !manifestPath) {
  throw new Error("Usage: node tools/verify_v3_two_pass_converter.js <routing.json.gz> <reference.csr> <manifest.json>");
}
const startedAt = Date.now();
const nodeBatch = Number(process.env.NAVI_NODE_BATCH || 50000);
const edgeBatch = Number(process.env.NAVI_EDGE_BATCH || 5000);
if (!Number.isSafeInteger(nodeBatch) || nodeBatch < 1 ||
    !Number.isSafeInteger(edgeBatch) || edgeBatch < 1) {
  throw new RangeError("NAVI_NODE_BATCH and NAVI_EDGE_BATCH must be positive safe integers");
}
let activePhase = "pass1";
let pass1PeakRssBytes = process.memoryUsage().rss;
let pass2PeakRssBytes = 0;
let verificationPeakRssBytes = 0;
let pass1StartRssBytes = pass1PeakRssBytes;
let pass1EndRssBytes = 0;
let pass2StartRssBytes = 0;
let pass2EndRssBytes = 0;
const sampleTimer = setInterval(() => {
  const currentRss = process.memoryUsage().rss;
  if (activePhase === "pass1") pass1PeakRssBytes = Math.max(pass1PeakRssBytes, currentRss);
  else if (activePhase === "pass2") pass2PeakRssBytes = Math.max(pass2PeakRssBytes, currentRss);
  else verificationPeakRssBytes = Math.max(verificationPeakRssBytes, currentRss);
}, 25);

async function runPass(factory, onFinished) {
  const converter = factory();
  const input = fs.createReadStream(gzipPath).pipe(zlib.createGunzip({chunkSize: 1 << 20}));
  for await (const chunk of input) {
    converter.push(new Uint8Array(chunk.buffer, chunk.byteOffset, chunk.byteLength));
  }
  const result = converter.finish();
  // Capture RSS and change phase immediately after converter.finish(), before
  // reference CSR, manifest or differential-comparison buffers are loaded.
  if (onFinished) onFinished();
  return result;
}

function section(data, manifest, name, Type) {
  const entry = manifest.sections[name];
  if (!entry || !Number.isSafeInteger(entry.offset) || !Number.isSafeInteger(entry.bytes) ||
      entry.offset < 0 || entry.bytes < 0 || entry.offset + entry.bytes > data.byteLength ||
      entry.bytes % Type.BYTES_PER_ELEMENT !== 0) {
    throw new Error("invalid CSR reference section: " + name);
  }
  return new Type(data.buffer, data.byteOffset + entry.offset, entry.bytes / Type.BYTES_PER_ELEMENT);
}
function equal(name, actual, expected) {
  if (actual.length !== expected.length) throw new Error(name + " length differs: " + actual.length + " != " + expected.length);
  for (let i = 0; i < actual.length; i++) {
    if (actual[i] !== expected[i]) throw new Error(name + " differs at index " + i + ": " + actual[i] + " != " + expected[i]);
  }
  console.log("PASS " + name + ": " + actual.length + " entries");
}

(async () => {
  try {
    const pass1Started = Date.now();
    const plan = await runPass(
      () => createV3TwoPassCounter({nodeBatch,edgeBatch}),
      () => {
        pass1EndRssBytes = process.memoryUsage().rss;
        pass1PeakRssBytes = Math.max(pass1PeakRssBytes, pass1EndRssBytes);
        activePhase = "pass2";
        pass2StartRssBytes = process.memoryUsage().rss;
        pass2PeakRssBytes = pass2StartRssBytes;
      }
    );
    const pass1ElapsedMs = Date.now() - pass1Started;

    const pass2Started = Date.now();
    const graph = await runPass(
      () => createV3TwoPassFiller(plan,{nodeBatch,edgeBatch}),
      () => {
        pass2EndRssBytes = process.memoryUsage().rss;
        pass2PeakRssBytes = Math.max(pass2PeakRssBytes, pass2EndRssBytes);
        activePhase = "verification";
        verificationPeakRssBytes = process.memoryUsage().rss;
      }
    );
    const pass2ElapsedMs = Date.now() - pass2Started;

    const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
    const data = fs.readFileSync(csrPath);
    equal("longitude_e7", graph.lon, section(data,manifest,"longitude_e7",Int32Array));
    equal("latitude_e7", graph.lat, section(data,manifest,"latitude_e7",Int32Array));
    equal("node_edge_offsets", graph.edgeStart, section(data,manifest,"node_edge_offsets",Uint32Array));
    equal("edge_target", graph.edgeTo, section(data,manifest,"edge_target",Uint32Array));
    equal("edge_length_km", graph.km, section(data,manifest,"edge_length_km",Float32Array));
    equal("edge_speed_kmh", graph.speed, section(data,manifest,"edge_speed_kmh",Float32Array));
    equal("edge_flags", Uint16Array.from(graph.flags), section(data,manifest,"edge_flags",Uint16Array));
    equal("edge_way_index", graph.way, section(data,manifest,"edge_way_index",Uint32Array));
    equal("restricted_node_ids", graph.restrictionNodeIds, section(data,manifest,"restricted_node_ids",Uint32Array));
    equal("restriction_offsets", graph.restrictionOffsets, section(data,manifest,"restriction_offsets",Uint32Array));
    equal("restriction_from_way", graph.restrictionFromWay, section(data,manifest,"restriction_from_way",Uint32Array));
    equal("restriction_to_way", graph.restrictionToWay, section(data,manifest,"restriction_to_way",Uint32Array));
    equal("restriction_kind", graph.restrictionKind, section(data,manifest,"restriction_kind",Uint8Array));
    equal("restriction_uturn", graph.restrictionUTurn, section(data,manifest,"restriction_uturn",Uint8Array));

    if (graph.nodeCount !== manifest.nodes || graph.edgeCount !== manifest.directedEdges ||
        graph.wayCount !== manifest.ways ||
        graph.turnRestrictionStats.seen !== manifest.turnRelationsSeen ||
        graph.turnRestrictionStats.compiled !== manifest.turnRowsCompiled ||
        graph.turnRestrictionStats.seen - graph.turnRestrictionStats.compiled !== manifest.turnRelationsSkipped) {
      throw new Error("two-pass counts differ from the CSR manifest");
    }
    const typedArrayBytes = [
      graph.nodeIds,graph.lon,graph.lat,graph.edgeStart,graph.edgeTo,graph.km,graph.speed,
      graph.flags,graph.highway,graph.layer,graph.name,graph.way,graph.restrictionNodeIds,
      graph.restrictionOffsets,graph.restrictionFromWay,graph.restrictionToWay,
      graph.restrictionKind,graph.restrictionUTurn
    ].reduce((sum,array)=>sum+array.byteLength,0);
    clearInterval(sampleTimer);
    console.log("PASS differential: all 14 NAVICSR1 sections match exactly");
    console.log("METRICS " + JSON.stringify({
      compressedBytes:fs.statSync(gzipPath).size,
      expandedBytes:graph.stats.scannedBytes,
      nodes:graph.nodeCount,directedEdges:graph.edgeCount,ways:graph.wayCount,
      turnRelations:graph.turnRestrictionStats.seen,
      compiledTurnRows:graph.turnRestrictionStats.compiled,
      typedArrayBytes,nodeBatch,edgeBatch,
      pass1ElapsedMs,pass2ElapsedMs,scanElapsedMs:pass1ElapsedMs+pass2ElapsedMs,
      totalElapsedMs:Date.now()-startedAt,
      pass1StartRssBytes,pass1EndRssBytes,pass1PeakRssBytes,
      pass2StartRssBytes,pass2EndRssBytes,pass2PeakRssBytes,
      verificationPeakRssBytes
    }));
  } catch (error) {
    clearInterval(sampleTimer);
    console.error(error.stack || error);
    process.exitCode=1;
  }
})();
