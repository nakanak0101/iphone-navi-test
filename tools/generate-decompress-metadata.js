"use strict";
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const zlib = require("node:zlib");

async function generate(packageRoot) {
  const root = path.resolve(packageRoot);
  const relative = "data/regions/chiba/chiba-routing.json.gz";
  const gzipPath = path.join(root,relative);
  const converterPath = path.join(root,"prototypes","v3-stream-converter.js");
  const catalogPath = path.join(root,"data","catalog.json");
  const buildReportPath = path.join(root,"data","regions","chiba","build-report.json");
  const mobileReportPath = path.join(root,"data","regions","chiba","mobile-payload-report.json");
  for (const file of [gzipPath,converterPath,catalogPath,buildReportPath,mobileReportPath]) {
    if (!fs.existsSync(file)) throw new Error("required candidate input is missing: "+path.relative(root,file));
  }

  const stat = fs.statSync(gzipPath);
  const hash = crypto.createHash("sha256");
  for await (const chunk of fs.createReadStream(gzipPath)) hash.update(chunk);
  const compressedSha256 = hash.digest("hex");

  const catalog = JSON.parse(fs.readFileSync(catalogPath,"utf8"));
  const entries = catalog && catalog.regions && catalog.regions.chiba && catalog.regions.chiba.files;
  const entry = Array.isArray(entries) ? entries.find(x=>x && x.key==="chiba-routing" && x.name==="chiba-routing.json.gz") : null;
  if (!entry || entry.bytes !== stat.size || entry.sha256 !== compressedSha256) {
    throw new Error("routing gzip does not match the Chiba catalog byte count and SHA-256");
  }

  const build = JSON.parse(fs.readFileSync(buildReportPath,"utf8"));
  const mobile = JSON.parse(fs.readFileSync(mobileReportPath,"utf8"));
  if (build.region !== "chiba" || mobile.region !== "chiba" ||
      !Number.isSafeInteger(build.nodes) || !Number.isSafeInteger(build.directedEdges) ||
      !Number.isSafeInteger(mobile.nodes) || !Number.isSafeInteger(mobile.directedEdges) ||
      !mobile.payloads || !mobile.payloads.routing ||
      mobile.payloads.routing.file !== "chiba-routing.json.gz" ||
      mobile.payloads.routing.verified !== true ||
      !Number.isSafeInteger(mobile.payloads.routing.decompressedBytes) ||
      mobile.payloads.routing.compressedBytes !== stat.size ||
      mobile.routingJsonBytes !== mobile.payloads.routing.decompressedBytes) {
    throw new Error("Chiba build/mobile report metadata is incomplete or has an unexpected schema");
  }
  if (build.nodes !== mobile.nodes || build.directedEdges !== mobile.directedEdges) {
    throw new Error("build-report and mobile-payload-report node/edge counts differ");
  }

  const { createV3StreamConverter } = require(converterPath);
  const converter = createV3StreamConverter({ progressBytes: 32 * 1024 * 1024 });
  let expandedBytes = 0;
  for await (const chunk of fs.createReadStream(gzipPath).pipe(zlib.createGunzip())) {
    expandedBytes += chunk.byteLength;
    converter.push(new Uint8Array(chunk.buffer,chunk.byteOffset,chunk.byteLength));
  }
  const graph = converter.finish();
  if (graph.stats.scannedBytes !== expandedBytes ||
      graph.nodeCount !== build.nodes || graph.edgeCount !== build.directedEdges ||
      expandedBytes !== mobile.payloads.routing.decompressedBytes ||
      graph.edgeStart.length !== graph.nodeCount+1 ||
      graph.edgeStart[0] !== 0 || graph.edgeStart[graph.nodeCount] !== graph.edgeCount) {
    throw new Error("stream converter output differs from catalog/build/mobile report expectations");
  }

  const metadata = {
    schemaVersion: 1,
    dataSchemaVersion: 3,
    region: "chiba",
    asset: "chiba-routing",
    sourcePath: relative,
    compressedBytes: stat.size,
    compressedSha256,
    catalogFingerprintMatch: true,
    expandedBytes,
    nodeCount: graph.nodeCount,
    edgeCount: graph.edgeCount,
    wayCount: graph.wayCount,
    nameCount: graph.names.length,
    highwayCount: graph.highways.length,
    builderReference: {
      buildReport: "data/regions/chiba/build-report.json",
      mobilePayloadReport: "data/regions/chiba/mobile-payload-report.json",
      nodeCount: build.nodes,
      edgeCount: build.directedEdges,
      expandedBytes: mobile.payloads.routing.decompressedBytes
    },
    builderCountsVerified: true,
    metadataSource: "CI converter result matched Chiba catalog SHA/bytes, build-report nodes/edges, and mobile-payload-report expandedBytes"
  };
  fs.writeFileSync(path.join(root,"decompress-memory-lab-meta.json"),JSON.stringify(metadata,null,2)+"\n");
  return metadata;
}

if (require.main === module) {
  generate(process.argv[2] || ".")
    .then(value=>process.stdout.write(JSON.stringify(value)+"\n"))
    .catch(error=>{
      process.stderr.write("FAIL: "+String(error && error.message || error)+"\n");
      process.exitCode=1;
    });
}
module.exports = { generate };
