import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import { createReadStream } from "node:fs";
import { createGunzip } from "node:zlib";

const packageDir = path.resolve(process.env.NAVI_PACKAGE_DIR || "");
const reportDir = path.resolve(process.env.NAVI_REPORT_DIR || "test-results/iphone-safari-sim");
const runId = String(process.env.NAVI_SOURCE_RUN_ID || "50584649410");

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

async function digestFile(file) {
  const hash = crypto.createHash("sha256");
  for await (const chunk of createReadStream(file)) hash.update(chunk);
  return hash.digest("hex");
}

async function countInflatedBytes(file) {
  const gunzip = createGunzip();
  createReadStream(file).pipe(gunzip);
  let bytes = 0;
  for await (const chunk of gunzip) bytes += chunk.byteLength;
  return bytes;
}

async function main() {
  assert(packageDir && fs.existsSync(path.join(packageDir, "index.html")),
    "Run artifact is missing index.html. Check the artifact run ID and name.");

  const catalogPath = path.join(packageDir, "data/catalog.json");
  assert(fs.existsSync(catalogPath), "Run artifact is missing data/catalog.json");
  const catalog = JSON.parse(fs.readFileSync(catalogPath, "utf8"));
  const chiba = catalog && catalog.regions && catalog.regions.chiba;
  assert(chiba && chiba.status === "ready", "Run artifact does not contain a ready Chiba package");
  assert(Array.isArray(chiba.files) && chiba.files.length >= 4,
    "Chiba catalog does not contain the expected four package entries");

  const files = [];
  for (const entry of chiba.files) {
    const relative = new URL(entry.url, "https://local.invalid/").pathname.replace(/^\/+/, "");
    const filePath = path.resolve(packageDir, relative);
    assert(filePath.startsWith(packageDir + path.sep), "Catalog file path escaped package root");
    const stat = fs.statSync(filePath);
    assert(stat.isFile(), "Missing package file: " + entry.name);
    assert(stat.size === entry.bytes,
      entry.name + " size mismatch: catalog=" + entry.bytes + ", actual=" + stat.size);
    const row = { key: entry.key, name: entry.name, bytes: stat.size };
    if (entry.sha256) {
      row.sha256 = await digestFile(filePath);
      assert(row.sha256.toLowerCase() === entry.sha256.toLowerCase(),
        entry.name + " SHA-256 mismatch");
    }
    files.push(row);
  }

  const routing = chiba.files.find(file => file.key === "chiba-routing");
  assert(routing, "Chiba routing entry is missing");
  const routingPath = path.join(packageDir, "data/regions/chiba", routing.name);
  const expandedBytes = await countInflatedBytes(routingPath);

  if (runId === "50584649410") {
    assert(routing.bytes === 77317862, "Run #165 routing gzip size changed");
    assert(expandedBytes === 937708008,
      "Run #165 routing expansion changed: " + expandedBytes);
    const actualHash = files.find(file => file.key === "chiba-routing").sha256;
    assert(actualHash === "24bc33521f53e19120ad0f4ba50aac8000592a4cf43b65d173f90fa8b770bb60",
      "Run #165 routing gzip SHA-256 differs from the pinned reference");
  }

  const assetsPath = path.join(packageDir, "assets/protomaps/offline-assets.json");
  const offlineAssets = JSON.parse(fs.readFileSync(assetsPath, "utf8"));
  assert(Array.isArray(offlineAssets) && offlineAssets.length > 0,
    "Offline map asset manifest is missing or empty");
  let missingOfflineAssets = 0;
  for (const relative of offlineAssets) {
    const local = path.resolve(packageDir, relative.replace(/^\.\//, ""));
    if (!local.startsWith(packageDir + path.sep) || !fs.existsSync(local)) missingOfflineAssets++;
  }
  assert(missingOfflineAssets === 0,
    "Offline map manifest references " + missingOfflineAssets + " missing files");

  fs.mkdirSync(reportDir, { recursive: true });
  const report = {
    sourceRunId: runId,
    packageRoot: "iphone-navi-chiba-offline-package",
    catalogVersion: chiba.version,
    files,
    routingExpandedUtf8Bytes: expandedBytes,
    routingJsonParsed: false,
    offlineAssetCount: offlineAssets.length,
    result: "PASS",
    notes: [
      "gzip expansion was streamed and counted; the 937 MB JSON text was not retained",
      "the routing JSON was not parsed and the full routing graph was not loaded into WebKit",
      "PMTiles was size-checked here; the browser phase tests the app shell and offline shell cache"
    ]
  };
  fs.writeFileSync(path.join(reportDir, "package-audit.json"), JSON.stringify(report, null, 2) + "\n");
  console.log(JSON.stringify(report, null, 2));
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
