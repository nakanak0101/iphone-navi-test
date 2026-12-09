#!/usr/bin/env node
"use strict";

const http = require("node:http");
const fs = require("node:fs/promises");
const { createReadStream } = require("node:fs");
const { createHash } = require("node:crypto");
const path = require("node:path");
const { webkit } = require("playwright");

async function hashFile(filePath) {
  const hash = createHash("sha256");
  for await (const chunk of createReadStream(filePath)) hash.update(chunk);
  return hash.digest("hex");
}
function mime(filePath) {
  return filePath.endsWith(".js") ? "text/javascript; charset=utf-8" :
    filePath.endsWith(".html") ? "text/html; charset=utf-8" : "application/octet-stream";
}
async function main() {
  const [vendorPath, archivePath, pagePath] = process.argv.slice(2);
  if (!vendorPath || !archivePath || !pagePath) {
    throw new Error("Usage: node pmtiles-webkit-browser-smoke.cjs <vendor/pmtiles.js> <chiba.pmtiles> <pmtiles-webkit-smoke.html>");
  }
  const archiveStat = await fs.stat(archivePath);
  const archiveSha = await hashFile(archivePath);
  const archiveHandle = await fs.open(archivePath, "r");
  const etag = '"' + archiveSha + '"';
  const sourceAdapterPath = path.resolve("experiments/offline-cache/pmtiles-indexeddb-source.js");
  let onlineRangeCount = 0;
  let onlineBytes = 0;

  const server = http.createServer(async (req, res) => {
    try {
      const url = new URL(req.url, "http://127.0.0.1");
      if (req.method !== "GET") {
        res.writeHead(405).end();
        return;
      }
      if (url.pathname === "/vendor/pmtiles.js") {
        const body = await fs.readFile(vendorPath);
        res.writeHead(200, { "Content-Type": "text/javascript; charset=utf-8", "Content-Length": body.length, "Cache-Control": "no-store" });
        res.end(body);
        return;
      }
      if (url.pathname === "/experiments/offline-cache/pmtiles-indexeddb-source.js") {
        const body = await fs.readFile(sourceAdapterPath);
        res.writeHead(200, { "Content-Type": "text/javascript; charset=utf-8", "Content-Length": body.length, "Cache-Control": "no-store" });
        res.end(body);
        return;
      }
      if (url.pathname === "/") {
        const body = await fs.readFile(pagePath);
        res.writeHead(200, { "Content-Type": "text/html; charset=utf-8", "Content-Length": body.length, "Cache-Control": "no-store" });
        res.end(body);
        return;
      }
      if (url.pathname === "/chiba.pmtiles") {
        const match = /^bytes=(\d+)-(\d+)$/.exec(req.headers.range || "");
        if (!match) {
          res.writeHead(400).end("A single byte Range request is required");
          return;
        }
        const start = Number(match[1]), end = Number(match[2]);
        if (!Number.isSafeInteger(start) || !Number.isSafeInteger(end) ||
            start < 0 || end < start || end >= archiveStat.size) {
          res.writeHead(416, { "Content-Range": "bytes */" + archiveStat.size }).end();
          return;
        }
        const length = end - start + 1;
        const body = Buffer.allocUnsafe(length);
        const read = await archiveHandle.read(body, 0, length, start);
        if (read.bytesRead !== length) {
          res.writeHead(500).end("Short archive read");
          return;
        }
        onlineRangeCount++;
        onlineBytes += length;
        res.writeHead(206, {
          "Content-Type": "application/octet-stream",
          "Content-Length": length,
          "Content-Range": "bytes " + start + "-" + end + "/" + archiveStat.size,
          "Accept-Ranges": "bytes",
          "Content-Encoding": "identity",
          "ETag": etag,
          "Cache-Control": "no-store"
        });
        res.end(body);
        return;
      }
      res.writeHead(404).end();
    } catch (error) {
      res.writeHead(500).end(String(error && error.stack || error));
    }
  });

  await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", resolve);
  });
  const address = server.address();
  const baseUrl = "http://127.0.0.1:" + address.port;
  let browser;
  try {
    browser = await webkit.launch({ headless: true });
    const context = await browser.newContext({ serviceWorkers: "block" });
    const baseQuery = new URLSearchParams({
      archiveSha,
      archiveSize: String(archiveStat.size),
      z: "10", x: "909", y: "406"
    });
    const pageErrors = [];
    const onlinePage = await context.newPage();
    onlinePage.on("pageerror", error => pageErrors.push(String(error)));
    await onlinePage.goto(baseUrl + "/?mode=online&" + baseQuery.toString(), { waitUntil: "load" });
    await onlinePage.waitForFunction(() => window.smokeResult !== undefined, null, { timeout: 120000 });
    const online = await onlinePage.evaluate(() => window.smokeResult);
    if (online.status !== "PASS") throw new Error("WebKit online phase failed: " + JSON.stringify(online));
    if (onlineRangeCount <= 0 || onlineBytes <= 0) throw new Error("WebKit online phase did not hit the archive Range endpoint");
    await onlinePage.close();

    const rangesBeforeOffline = onlineRangeCount;
    const offlineQuery = new URLSearchParams({
      ...Object.fromEntries(baseQuery.entries()),
      mode: "offline",
      expectedTileSha: online.tileSha256
    });
    const offlinePage = await context.newPage();
    offlinePage.on("pageerror", error => pageErrors.push(String(error)));
    await offlinePage.goto(baseUrl + "/?mode=offline&" + offlineQuery.toString(), { waitUntil: "load" });
    await offlinePage.waitForFunction(() => window.smokeResult !== undefined, null, { timeout: 120000 });
    const offline = await offlinePage.evaluate(() => window.smokeResult);
    if (offline.status !== "PASS") throw new Error("WebKit offline phase failed: " + JSON.stringify(offline));
    if (online.tileSha256 !== offline.tileSha256) throw new Error("WebKit reload changed tile digest");
    if (onlineRangeCount !== rangesBeforeOffline) throw new Error("Offline page unexpectedly requested archive bytes");
    if (pageErrors.length) throw new Error("Browser page errors: " + pageErrors.join(" | "));

    console.log(JSON.stringify({
      result: "PASS",
      classification: "real Chiba PMTiles artifact + official vendored PMTiles JS + native Playwright WebKit IndexedDB; Linux WebKit, not iPhone Safari",
      webkitVersion: browser.version(),
      archiveBytes: archiveStat.size,
      archiveSha256: archiveSha,
      online,
      offline,
      onlineHttpRangeCount: onlineRangeCount,
      onlineHttpRangeBytes: onlineBytes,
      offlineHttpRangeCountDelta: onlineRangeCount - rangesBeforeOffline,
      pageReloadBetweenPhases: true,
      browserPageErrors: pageErrors
    }, null, 2));
    await offlinePage.close();
    await context.close();
  } finally {
    if (browser) await browser.close();
    await archiveHandle.close();
    await new Promise(resolve => server.close(resolve));
  }
}
main().catch(error => {
  console.error(error && error.stack || error);
  process.exitCode = 1;
});
