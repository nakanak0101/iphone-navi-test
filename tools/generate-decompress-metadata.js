"use strict";
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const zlib = require("node:zlib");

async function generate(packageRoot) {
  const root = path.resolve(packageRoot);
  const gzipPath = path.join(root,"data","regions","chiba","chiba-routing.json.gz");
  const converterPath = path.join(root,"prototypes","v3-stream-converter.js");
  const catalogPath = path.join(root,"data","catalog.json");
  if (!fs.existsSync(gzipPath) || !fs.existsSync(converterPath) || !fs.existsSync(catalogPath)) {
    throw new Error("candidate package is missing the Chiba routing gzip, catalog, or converter");
  }
  const catalog = JSON.parse(fs.readFileSync(catalogPath,"utf8"));
  const region = catalog.regions && catalog.regions.chiba;
  const entry = region && Array.isArray(region.files) ? region.files.find(x=>x && x.name==="chiba-routing.json.gz") : null;
  if (!entry) throw new Error("catalog has no chiba-routing.json.gz entry");
  const stat = fs.statSync(gzipPath);
  const hash = crypto.createHash("sha256");
  for await (const chunk of fs.createReadStream(gzipPath)) hash.update(chunk);
  const compressedSha256 = hash.digest("hex");
  if (stat.size !== entry.bytes || compressedSha256 !== entry.sha256) {
    throw new Error("routing gzip does not match the catalog byte count and SHA-256");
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
  const metadata = {
    schemaVersion: 1,
    dataSchemaVersion: 3,
    region: "chiba",
    asset: "chiba-routing",
    sourcePath: "data/regions/chiba/chiba-routing.json.gz",
    compressedBytes: stat.size,
    compressedSha256,
    expandedBytes,
    nodeCount: graph.nodeCount,
    edgeCount: graph.edgeCount,
    wayCount: graph.wayCount,
    nameCount: graph.names.length,
    highwayCount: graph.highways.length,
    metadataSource: "CI stream-converter output"
  };
  fs.writeFileSync(path.join(root,"decompress-memory-lab-meta.json"),JSON.stringify(metadata,null,2)+"\n");
  return metadata;
}

if (require.main === module) {
  generate(process.argv[2] || ".").then(value=> {
    process.stdout.write(JSON.stringify(value)+"\n");
  }).catch(error=> {
    process.stderr.write("FAIL: "+String(error && error.message || error)+"\n");
    process.exitCode=1;
  });
}
module.exports = { generate };
