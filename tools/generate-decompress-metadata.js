"use strict";
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const zlib = require("node:zlib");

function findCounts(value, seen = new Set()) {
  if (!value || typeof value !== "object" || seen.has(value)) return null;
  seen.add(value);
  if (Number.isSafeInteger(value.nodeCount) && Number.isSafeInteger(value.edgeCount)) {
    return { nodeCount: value.nodeCount, edgeCount: value.edgeCount,
      expandedBytes: Number.isSafeInteger(value.expandedBytes) ? value.expandedBytes : null };
  }
  for (const child of Object.values(value)) {
    const found = findCounts(child, seen);
    if (found) return found;
  }
  return null;
}
async function generate(packageRoot) {
  const root = path.resolve(packageRoot);
  const gzipPath = path.join(root,"data","regions","chiba","chiba-routing.json.gz");
  const converterPath = path.join(root,"prototypes","v3-stream-converter.js");
  const catalogPath = path.join(root,"data","catalog.json");
  if (!fs.existsSync(gzipPath) || !fs.existsSync(converterPath) || !fs.existsSync(catalogPath)) {
    throw new Error("candidate package is missing the Chiba routing gzip, catalog, or converter");
  }
  const catalogBytes = fs.readFileSync(catalogPath);
  const catalogText = catalogBytes.toString("utf8");
  const stat = fs.statSync(gzipPath);
  const hash = crypto.createHash("sha256");
  for await (const chunk of fs.createReadStream(gzipPath)) hash.update(chunk);
  const compressedSha256 = hash.digest("hex");
  const catalogFingerprintMatch = catalogText.includes(compressedSha256) && catalogText.includes(String(stat.size));

  let builderReference = null, builderCountsVerified = false;
  const reportCandidates = ["data/build-report.json","build-report.json"];
  for (const rel of reportCandidates) {
    const reportPath = path.join(root,rel);
    if (!fs.existsSync(reportPath)) continue;
    try {
      const report = JSON.parse(fs.readFileSync(reportPath,"utf8"));
      const counts = findCounts(report);
      if (counts) {
        builderReference = { path: rel, ...counts };
        builderCountsVerified = counts.nodeCount > 0 && counts.edgeCount > 0 &&
          (counts.expandedBytes === null || counts.expandedBytes === 0);
        break;
      }
    } catch (_) {}
  }

  const { createV3StreamConverter } = require(converterPath);
  const converter = createV3StreamConverter({ progressBytes: 32 * 1024 * 1024 });
  let expandedBytes = 0;
  for await (const chunk of fs.createReadStream(gzipPath).pipe(zlib.createGunzip())) {
    expandedBytes += chunk.byteLength;
    converter.push(new Uint8Array(chunk.buffer,chunk.byteOffset,chunk.byteLength));
  }
  const graph = converter.finish();
  if (graph.stats.scannedBytes !== expandedBytes || graph.nodeCount <= 0 || graph.edgeCount <= 0 ||
      graph.edgeStart.length !== graph.nodeCount+1 || graph.edgeStart[graph.nodeCount] !== graph.edgeCount) {
    throw new Error("stream converter output failed the metadata consistency check");
  }
  if (builderReference) {
    if (builderReference.nodeCount !== graph.nodeCount ||
        builderReference.edgeCount !== graph.edgeCount ||
        (builderReference.expandedBytes !== null && builderReference.expandedBytes !== expandedBytes)) {
      throw new Error("stream converter counts differ from the independent build-report");
    }
    builderCountsVerified = true;
  }
  const metadata = {
    schemaVersion: 1, dataSchemaVersion: 3, region: "chiba", asset: "chiba-routing",
    sourcePath: "data/regions/chiba/chiba-routing.json.gz",
    compressedBytes: stat.size, compressedSha256, catalogFingerprintMatch,
    expandedBytes, nodeCount: graph.nodeCount, edgeCount: graph.edgeCount,
    wayCount: graph.wayCount, nameCount: graph.names.length, highwayCount: graph.highways.length,
    builderReference, builderCountsVerified,
    metadataSource: "CI stream-converter output; independent builder counts verified only when build-report is present"
  };
  fs.writeFileSync(path.join(root,"decompress-memory-lab-meta.json"),JSON.stringify(metadata,null,2)+"\n");
  return metadata;
}
if (require.main === module) {
  generate(process.argv[2] || ".").then(value=>process.stdout.write(JSON.stringify(value)+"\n"))
    .catch(error=>{process.stderr.write("FAIL: "+String(error && error.message || error)+"\n");process.exitCode=1;});
}
module.exports = { generate, findCounts };
