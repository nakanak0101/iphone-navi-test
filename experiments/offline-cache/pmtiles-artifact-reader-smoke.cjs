#!/usr/bin/env node
"use strict";

require("fake-indexeddb/auto");
const fs = require("node:fs/promises");
const { createReadStream } = require("node:fs");
const { createHash } = require("node:crypto");
const vm = require("node:vm");
const RangeSource = require("./pmtiles-indexeddb-source.js");

async function sha256File(path) {
  const hash = createHash("sha256");
  for await (const chunk of createReadStream(path)) hash.update(chunk);
  return hash.digest("hex");
}
function bufferFromData(value) {
  if (value instanceof ArrayBuffer) return Buffer.from(value);
  if (ArrayBuffer.isView(value)) return Buffer.from(value.buffer, value.byteOffset, value.byteLength);
  throw new TypeError("PMTiles reader returned a non-byte tile payload");
}
function lonLatToTile(lon, lat, zoom) {
  const scale = 2 ** zoom;
  const x = Math.max(0, Math.min(scale - 1, Math.floor((lon + 180) / 360 * scale)));
  const latRad = lat * Math.PI / 180;
  const y = Math.max(0, Math.min(scale - 1,
    Math.floor((1 - Math.asinh(Math.tan(latRad)) / Math.PI) / 2 * scale)));
  return { z: zoom, x, y };
}
function loadPMTilesBundle(bundlePath) {
  const code = require("node:fs").readFileSync(bundlePath, "utf8");
  const moduleObject = { exports: {} };
  const sandbox = {
    module: moduleObject,
    exports: moduleObject.exports,
    console,
    Buffer,
    process,
    setTimeout,
    clearTimeout,
    setInterval,
    clearInterval,
    TextEncoder,
    TextDecoder,
    Uint8Array,
    ArrayBuffer,
    DataView,
    Map,
    Set,
    WeakMap,
    Promise,
    URL,
    URLSearchParams,
    AbortController,
    AbortSignal,
    DOMException,
    Blob,
    Response,
    Request,
    Headers,
    DecompressionStream,
    CompressionStream,
    fetch,
    performance,
    crypto: globalThis.crypto,
  };
  sandbox.window = sandbox;
  sandbox.self = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(code, sandbox, { filename: bundlePath, timeout: 10000 });
  const candidates = [moduleObject.exports, sandbox.pmtiles, sandbox.PMTiles, sandbox.default];
  const lib = candidates.find(value => value &&
    (typeof value.PMTiles === "function" || typeof value.default?.PMTiles === "function" ||
     typeof value === "function"));
  if (!lib) {
    const globals = Object.keys(sandbox).filter(key => /pm.?tiles/i.test(key));
    throw new Error("Cannot locate PMTiles constructor in vendored bundle. module exports: " +
      Object.keys(moduleObject.exports || {}).join(",") + "; globals: " + globals.join(","));
  }
  const PMTiles = typeof lib === "function" ? lib : lib.PMTiles || lib.default?.PMTiles || lib.default;
  if (typeof PMTiles !== "function") throw new Error("Vendored bundle did not expose PMTiles class");
  return PMTiles;
}
async function main() {
  const [bundlePath, archivePath] = process.argv.slice(2);
  if (!bundlePath || !archivePath) throw new Error("Usage: node pmtiles-artifact-reader-smoke.cjs <vendor/pmtiles.js> <chiba.pmtiles>");
  const archiveStat = await fs.stat(archivePath);
  const archiveDigest = await sha256File(archivePath);
  const archiveKey = "sha256:" + archiveDigest;
  const PMTiles = loadPMTilesBundle(bundlePath);
  const file = await fs.open(archivePath, "r");
  const fileSource = {
    getKey: () => "chiba-local-file:" + archiveDigest,
    async getBytes(offset, length, signal) {
      if (signal?.aborted) throw signal.reason || new Error("Aborted");
      if (!Number.isSafeInteger(offset) || !Number.isSafeInteger(length) ||
          offset < 0 || length <= 0 || offset + length > archiveStat.size) {
        throw new RangeError("Official PMTiles reader requested an invalid file range");
      }
      const chunk = Buffer.allocUnsafe(length);
      const result = await file.read(chunk, 0, length, offset);
      if (result.bytesRead !== length) throw new Error("Short local PMTiles read");
      return { data: chunk.buffer.slice(chunk.byteOffset, chunk.byteOffset + chunk.byteLength) };
    }
  };

  const dbName = "chiba-pmtiles-range-smoke-" + archiveDigest.slice(0, 16);
  const onlineSource = RangeSource.createIndexedDBRangeSource({
    indexedDB,
    dbName,
    archiveKey,
    onlineSource: fileSource
  });
  const onlineReader = new PMTiles(onlineSource);

  const sample = {
    minLon: 139.6845675, minLat: 34.8543189,
    maxLon: 140.9368818, maxLat: 36.1491612,
    centerLon: 140.3107247, centerLat: 35.5017401
  };
  const candidates = [];
  for (const zoom of [10, 11, 9, 12, 13, 8, 14, 15]) {
    for (let iy = 0; iy <= 6; iy++) {
      for (let ix = 0; ix <= 6; ix++) {
        const lon = sample.minLon + (sample.maxLon - sample.minLon) * ix / 6;
        const lat = sample.minLat + (sample.maxLat - sample.minLat) * iy / 6;
        candidates.push(lonLatToTile(lon, lat, zoom));
      }
    }
    candidates.push(lonLatToTile(sample.centerLon, sample.centerLat, zoom));
  }

  let selected = null;
  for (const coordinate of candidates) {
    const tile = await onlineReader.getZxy(coordinate.z, coordinate.x, coordinate.y);
    if (tile?.data && bufferFromData(tile.data).byteLength > 0) {
      selected = { coordinate, data: bufferFromData(tile.data) };
      break;
    }
  }
  if (!selected) throw new Error("No non-empty Chiba tile found in the sampled Z/X/Y grid");

  const onlineStats = onlineSource.stats();
  if (onlineStats.bytesFromOnline <= 0 || onlineStats.idbHits !== 0) {
    throw new Error("Online pass did not populate the IndexedDB range store as expected");
  }
  await onlineSource.close();
  await file.close();

  const offlineSource = RangeSource.createIndexedDBRangeSource({
    indexedDB,
    dbName,
    archiveKey
  });
  const offlineReader = new PMTiles(offlineSource);
  const offlineTile = await offlineReader.getZxy(
    selected.coordinate.z, selected.coordinate.x, selected.coordinate.y
  );
  if (!offlineTile?.data) throw new Error("Offline PMTiles reader returned no tile");
  const offlineBytes = bufferFromData(offlineTile.data);
  if (!offlineBytes.equals(selected.data)) throw new Error("Offline tile bytes differ from online tile bytes");
  const offlineStats = offlineSource.stats();
  if (offlineStats.idbHits <= 0 || offlineStats.bytesFromIDB <= 0 || offlineStats.onlineMisses !== 0) {
    throw new Error("Offline pass unexpectedly missed the persisted range cache");
  }
  await offlineSource.close();

  const report = {
    result: "PASS",
    classification: "real Chiba PMTiles artifact + official vendored PMTiles JS reader + fake IndexedDB API",
    archiveBytes: archiveStat.size,
    archiveSha256: archiveDigest,
    tile: selected.coordinate,
    tileBytes: selected.data.byteLength,
    onlineRangesStored: onlineStats.onlineMisses,
    onlineBytesStored: onlineStats.bytesFromOnline,
    offlineRangeRequests: offlineStats.requests,
    offlineRangeCacheHits: offlineStats.idbHits,
    offlineBytesServed: offlineStats.bytesFromIDB,
    offlineTileSha256: createHash("sha256").update(offlineBytes).digest("hex"),
    archiveBytesReadRatio: Number((onlineStats.bytesFromOnline / archiveStat.size).toFixed(6)),
    networkOrFileSourceUsedDuringOfflinePass: false
  };
  console.log(JSON.stringify(report, null, 2));
  if (process.env.PMTILES_SMOKE_REPORT) {
    await fs.writeFile(process.env.PMTILES_SMOKE_REPORT, JSON.stringify(report, null, 2));
  }
}
main().catch(error => {
  console.error(error && error.stack || error);
  process.exitCode = 1;
});
