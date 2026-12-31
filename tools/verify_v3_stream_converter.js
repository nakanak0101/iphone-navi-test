#!/usr/bin/env node
"use strict";
// Full-data differential check: gzip JSON -> browser-safe streaming typed arrays,
// compared byte-for-byte with a NAVICSR1 binary built from that same JSON.gz.
const fs = require("node:fs");
const zlib = require("node:zlib");
const { createV3StreamConverter } = require("../experiments/v3-stream-converter.js");

const [gzipPath, csrPath, manifestPath] = process.argv.slice(2);
if (!gzipPath || !csrPath || !manifestPath) {
  throw new Error("Usage: node tools/verify_v3_stream_converter.js <routing.json.gz> <reference.csr> <manifest.json>");
}
const startedAt = Date.now();
let peakRss = process.memoryUsage().rss;
const sampleTimer = setInterval(() => {
  peakRss = Math.max(peakRss, process.memoryUsage().rss);
}, 25);
const samplePeak = () => { peakRss = Math.max(peakRss, process.memoryUsage().rss); };
const converter = createV3StreamConverter();
const input = fs.createReadStream(gzipPath).pipe(zlib.createGunzip({ chunkSize: 1 << 20 }));
let settled = false;
input.on("data", chunk => {
  if (settled) return;
  try { converter.push(new Uint8Array(chunk.buffer, chunk.byteOffset, chunk.byteLength)); }
  catch (error) { settled = true; input.destroy(error); }
});
input.on("error", error => {
  if (!settled) {
    settled = true;
    clearInterval(sampleTimer);
    console.error(error.stack || error);
    process.exitCode = 1;
  }
});
input.on("end", () => {
  if (settled) return;
  try {
    const graph = converter.finish();
    samplePeak();
    const conversionPeakRssBytes = peakRss;
    const conversionFinishedAt = Date.now();
    const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
    const data = fs.readFileSync(csrPath);
    function section(name, Type) {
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
        if (actual[i] !== expected[i]) {
          throw new Error(name + " differs at index " + i + ": " + actual[i] + " != " + expected[i]);
        }
      }
      console.log("PASS " + name + ": " + actual.length + " entries");
    }
    equal("longitude_e7", graph.lon, section("longitude_e7", Int32Array));
    equal("latitude_e7", graph.lat, section("latitude_e7", Int32Array));
    equal("node_edge_offsets", graph.edgeStart, section("node_edge_offsets", Uint32Array));
    equal("edge_target", graph.edgeTo, section("edge_target", Uint32Array));
    equal("edge_length_km", graph.km, section("edge_length_km", Float32Array));
    equal("edge_speed_kmh", graph.speed, section("edge_speed_kmh", Float32Array));
    equal("edge_flags", Uint16Array.from(graph.flags), section("edge_flags", Uint16Array));
    equal("edge_way_index", graph.way, section("edge_way_index", Uint32Array));
    equal("restricted_node_ids", graph.restrictionNodeIds, section("restricted_node_ids", Uint32Array));
    equal("restriction_offsets", graph.restrictionOffsets, section("restriction_offsets", Uint32Array));
    equal("restriction_from_way", graph.restrictionFromWay, section("restriction_from_way", Uint32Array));
    equal("restriction_to_way", graph.restrictionToWay, section("restriction_to_way", Uint32Array));
    equal("restriction_kind", graph.restrictionKind, section("restriction_kind", Uint8Array));
    equal("restriction_uturn", graph.restrictionUTurn, section("restriction_uturn", Uint8Array));

    if (graph.nodeCount !== manifest.nodes || graph.edgeCount !== manifest.directedEdges ||
        graph.wayCount !== manifest.ways ||
        graph.turnRestrictionStats.seen !== manifest.turnRelationsSeen ||
        graph.turnRestrictionStats.compiled !== manifest.turnRowsCompiled ||
        graph.turnRestrictionStats.seen - graph.turnRestrictionStats.compiled !== manifest.turnRelationsSkipped) {
      throw new Error("converter counts differ from CSR manifest: " + JSON.stringify({
        nodes: graph.nodeCount, expectedNodes: manifest.nodes,
        edges: graph.edgeCount, expectedEdges: manifest.directedEdges,
        ways: graph.wayCount, expectedWays: manifest.ways,
        restrictions: graph.turnRestrictionStats, expectedTurnRelations: manifest.turnRelationsSeen,
        expectedCompiled: manifest.turnRowsCompiled, expectedSkipped: manifest.turnRelationsSkipped
      }));
    }
    samplePeak();
    const verificationPeakRssBytes = peakRss;
    const verifiedAt = Date.now();
    clearInterval(sampleTimer);
    console.log("PASS counts: nodes=" + graph.nodeCount + " edges=" + graph.edgeCount +
      " ways=" + graph.wayCount + " restrictions=" + graph.turnRestrictionStats.seen +
      "/" + graph.turnRestrictionStats.compiled);
    const arrayBytes = [
      graph.nodeIds, graph.lon, graph.lat, graph.edgeStart, graph.edgeTo, graph.km,
      graph.speed, graph.flags, graph.highway, graph.layer, graph.name, graph.way,
      graph.restrictionNodeIds, graph.restrictionOffsets, graph.restrictionFromWay,
      graph.restrictionToWay, graph.restrictionKind, graph.restrictionUTurn
    ].reduce((sum, array) => sum + array.byteLength, 0);
    console.log("PASS differential: all 14 NAVICSR1 sections match exactly");
    console.log("METRICS " + JSON.stringify({
      compressedBytes: fs.statSync(gzipPath).size,
      expandedBytes: graph.stats.scannedBytes,
      nodes: graph.nodeCount,
      directedEdges: graph.edgeCount,
      ways: graph.wayCount,
      turnRelations: graph.turnRestrictionStats.seen,
      compiledTurnRows: graph.turnRestrictionStats.compiled,
      typedArrayBytes: arrayBytes,
      conversionElapsedMs: conversionFinishedAt - startedAt,
      verificationElapsedMs: verifiedAt - conversionFinishedAt,
      conversionPeakRssBytes,
      verificationPeakRssBytes
    }));
  } catch (error) {
    clearInterval(sampleTimer);
    console.error(error.stack || error);
    process.exitCode = 1;
  }
});
