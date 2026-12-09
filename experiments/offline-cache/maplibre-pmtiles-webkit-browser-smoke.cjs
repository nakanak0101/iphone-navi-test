#!/usr/bin/env node
"use strict";

const http = require("node:http");
const fs = require("node:fs/promises");
const { createReadStream } = require("node:fs");
const { createHash } = require("node:crypto");
const path = require("node:path");
const { webkit } = require("playwright");

async function sha256File(filePath) {
  const hash = createHash("sha256");
  for await (const chunk of createReadStream(filePath)) hash.update(chunk);
  return hash.digest("hex");
}
function mime(filePath) {
  const ext = path.extname(filePath).toLowerCase();
  return ({
    ".js":"text/javascript; charset=utf-8",
    ".css":"text/css; charset=utf-8",
    ".html":"text/html; charset=utf-8",
    ".json":"application/json; charset=utf-8",
    ".pbf":"application/x-protobuf",
    ".png":"image/png",
    ".svg":"image/svg+xml",
    ".woff":"font/woff",
    ".woff2":"font/woff2"
  })[ext] || "application/octet-stream";
}
async function readFileResponse(res, filePath) {
  const body = await fs.readFile(filePath);
  res.writeHead(200, {
    "Content-Type":mime(filePath),
    "Content-Length":body.length,
    "Cache-Control":"no-store"
  });
  res.end(body);
}
async function main() {
  const [artifactRootArg, archivePathArg, pagePathArg, tileReportArg] = process.argv.slice(2);
  if (!artifactRootArg || !archivePathArg || !pagePathArg || !tileReportArg) {
    throw new Error("Usage: node maplibre-pmtiles-webkit-browser-smoke.cjs <artifact-root> <chiba.pmtiles> <smoke.html> <pmtiles-smoke-report.json>");
  }
  const artifactRoot = path.resolve(artifactRootArg);
  const archivePath = path.resolve(archivePathArg);
  const pagePath = path.resolve(pagePathArg);
  const tileReportPath = path.resolve(tileReportArg);
  const tileReport = JSON.parse(await fs.readFile(tileReportPath,"utf8"));
  if (tileReport.result !== "PASS" || !tileReport.tile || !tileReport.archiveSha256) {
    throw new Error("A successful real Chiba PMTiles tile report is required");
  }
  const archiveStat = await fs.stat(archivePath);
  const archiveSha = await sha256File(archivePath);
  if (archiveStat.size !== tileReport.archiveBytes || archiveSha !== tileReport.archiveSha256) {
    throw new Error("MapLibre smoke archive does not match the preceding PMTiles tile report");
  }
  const archiveHandle = await fs.open(archivePath,"r");
  const etag = '"' + archiveSha + '"';
  const sourceAdapterPath = path.resolve("experiments/offline-cache/pmtiles-indexeddb-source.js");
  let onlineRangeCount = 0;
  let onlineRangeBytes = 0;
  let offlineRangeCount = 0;
  let offlinePhase = false;

  const server = http.createServer(async (req,res)=>{
    try {
      const url = new URL(req.url,"http://127.0.0.1");
      if (req.method !== "GET") { res.writeHead(405).end(); return; }
      if (url.pathname === "/") { await readFileResponse(res,pagePath); return; }
      if (url.pathname === "/experiments/offline-cache/pmtiles-indexeddb-source.js") {
        await readFileResponse(res,sourceAdapterPath); return;
      }
      if (url.pathname === "/chiba.pmtiles") {
        if (offlinePhase) {
          offlineRangeCount++;
          res.writeHead(503,{"Cache-Control":"no-store"}).end("Offline render must not access archive network ranges");
          return;
        }
        const match = /^bytes=(\\d+)-(\\d+)$/.exec(req.headers.range || "");
        if (!match) { res.writeHead(400).end("A single HTTP byte Range is required"); return; }
        const start=Number(match[1]), end=Number(match[2]);
        if (!Number.isSafeInteger(start)||!Number.isSafeInteger(end)||start<0||end<start||end>=archiveStat.size) {
          res.writeHead(416,{"Content-Range":"bytes */"+archiveStat.size}).end(); return;
        }
        const length=end-start+1, body=Buffer.allocUnsafe(length);
        const read=await archiveHandle.read(body,0,length,start);
        if (read.bytesRead!==length) { res.writeHead(500).end("Short PMTiles archive read"); return; }
        onlineRangeCount++; onlineRangeBytes+=length;
        res.writeHead(206,{
          "Content-Type":"application/octet-stream",
          "Content-Length":length,
          "Content-Range":"bytes "+start+"-"+end+"/"+archiveStat.size,
          "Accept-Ranges":"bytes",
          "Content-Encoding":"identity",
          "ETag":etag,
          "Cache-Control":"no-store"
        });
        res.end(body); return;
      }
      const relative = decodeURIComponent(url.pathname.slice(1));
      const candidate = path.resolve(artifactRoot,relative);
      if (!candidate.startsWith(artifactRoot + path.sep)) {
        res.writeHead(403).end("Path traversal rejected"); return;
      }
      try { await readFileResponse(res,candidate); }
      catch (error) {
        if (error.code==="ENOENT" || error.code==="EISDIR") res.writeHead(404).end("Asset not found");
        else throw error;
      }
    } catch (error) {
      if (!res.headersSent) res.writeHead(500);
      res.end(String(error && error.stack || error));
    }
  });

  await new Promise((resolve,reject)=>{
    server.once("error",reject);
    server.listen(0,"127.0.0.1",resolve);
  });
  const address=server.address();
  const baseUrl="http://127.0.0.1:"+address.port;
  let browser;
  try {
    browser=await webkit.launch({headless:true});
    const context=await browser.newContext({serviceWorkers:"block"});
    const sample=tileReport.tile;
    const query=new URLSearchParams({
      archiveSha,archiveSize:String(archiveStat.size),
      z:String(sample.z),x:String(sample.x),y:String(sample.y)
    });
    const pageErrors=[];
    const onlinePage=await context.newPage();
    onlinePage.on("pageerror",error=>pageErrors.push(String(error)));
    await onlinePage.goto(baseUrl+"/?mode=online&"+query.toString(),{waitUntil:"load"});
    await onlinePage.waitForFunction(()=>window.mapSmokeResult!==undefined,null,{timeout:120000});
    const online=await onlinePage.evaluate(()=>window.mapSmokeResult);
    if(online.status!=="PASS") {
      console.error("MAPLIBRE_ONLINE_DIAGNOSTIC="+JSON.stringify(online,null,2));
      throw new Error("MapLibre online render failed: "+JSON.stringify(online));
    }
    if(onlineRangeCount<=0||onlineRangeBytes<=0) throw new Error("MapLibre online pass did not request any PMTiles byte ranges");
    if(online.renderedFeatureCount<=0) throw new Error("MapLibre online pass reported no rendered vector features");
    await onlinePage.close();

    offlinePhase=true;
    const offlinePage=await context.newPage();
    offlinePage.on("pageerror",error=>pageErrors.push(String(error)));
    await offlinePage.goto(baseUrl+"/?mode=offline&"+query.toString(),{waitUntil:"load"});
    await offlinePage.waitForFunction(()=>window.mapSmokeResult!==undefined,null,{timeout:120000});
    const offline=await offlinePage.evaluate(()=>window.mapSmokeResult);
    if(offline.status!=="PASS") {
      console.error("MAPLIBRE_OFFLINE_DIAGNOSTIC="+JSON.stringify(offline,null,2));
      throw new Error("MapLibre offline render failed: "+JSON.stringify(offline));
    }
    if(offline.renderedFeatureCount<=0) throw new Error("MapLibre offline pass reported no rendered vector features");
    if(offlineRangeCount!==0) throw new Error("Offline MapLibre render attempted to fetch PMTiles ranges over the network");
    if(online.selectedTile.z!==offline.selectedTile.z||online.selectedTile.x!==offline.selectedTile.x||online.selectedTile.y!==offline.selectedTile.y) {
      throw new Error("Online/offline MapLibre renders used different Chiba tile coordinates");
    }
    if(pageErrors.length) throw new Error("WebKit page errors: "+pageErrors.join(" | "));
    console.log(JSON.stringify({
      result:"PASS",
      classification:"real Chiba PMTiles + vendored MapLibre GL JS + vendored PMTiles Protocol + Protomaps Basemaps + native Linux WebKit IndexedDB; not iPhone Safari",
      maplibreVersion:online.maplibreVersion||null,
      pmtilesVersion:3,
      archiveBytes:archiveStat.size,
      archiveSha256:archiveSha,
      sampleTile:sample,
      online,
      offline,
      onlineRangeCount,
      onlineRangeBytes,
      offlineRangeCount,
      pageErrors
    },null,2));
    await offlinePage.close();
    await context.close();
  } finally {
    if(browser) await browser.close();
    await archiveHandle.close();
    await new Promise(resolve=>server.close(resolve));
  }
}
main().catch(error=>{
  console.error(error&&error.stack||error);
  process.exitCode=1;
});
