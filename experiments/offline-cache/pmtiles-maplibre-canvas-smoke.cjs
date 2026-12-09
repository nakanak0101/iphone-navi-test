#!/usr/bin/env node
"use strict";

const http = require("node:http");
const fs = require("node:fs/promises");
const { createReadStream } = require("node:fs");
const { createHash } = require("node:crypto");
const path = require("node:path");
const { webkit } = require("playwright");

async function hashFile(filePath) {
  const hash=createHash("sha256");
  for await(const chunk of createReadStream(filePath))hash.update(chunk);
  return hash.digest("hex");
}
async function main(){
  const [vendorRoot,archivePath,pagePath]=process.argv.slice(2);
  if(!vendorRoot||!archivePath||!pagePath)throw new Error("Usage: node pmtiles-maplibre-canvas-smoke.cjs <vendor-root> <chiba.pmtiles> <canvas-page>");
  const stat=await fs.stat(archivePath);
  const sha=await hashFile(archivePath);
  const etag='"'+sha+'"';
  const file=await fs.open(archivePath,"r");
  const root=path.resolve(vendorRoot);
  const allowed=new Set(["maplibre-gl.js","maplibre-gl.css","pmtiles.js","basemaps.js"]);
  const requests={range:0,bytes:0,full:0};
  const server=http.createServer(async(req,res)=>{
    try{
      const url=new URL(req.url,"http://127.0.0.1");
      if(req.method!=="GET"){res.writeHead(405).end();return;}
      if(url.pathname==="/"){
        const body=await fs.readFile(pagePath);
        res.writeHead(200,{"Content-Type":"text/html; charset=utf-8","Content-Length":body.length,"Cache-Control":"no-store"}).end(body);return;
      }
      if(url.pathname==="/experiments/offline-cache/pmtiles-indexeddb-source.js"){
        const body=await fs.readFile(path.resolve("experiments/offline-cache/pmtiles-indexeddb-source.js"));
        res.writeHead(200,{"Content-Type":"text/javascript; charset=utf-8","Content-Length":body.length,"Cache-Control":"no-store"}).end(body);return;
      }
      if(url.pathname==="/chiba.pmtiles"){
        const range=/^bytes=(\d+)-(\d+)$/.exec(req.headers.range||"");
        if(!range){requests.full++;res.writeHead(200,{"Content-Length":stat.size,"ETag":etag}).end();return;}
        const start=Number(range[1]),end=Number(range[2]),length=end-start+1;
        if(!Number.isSafeInteger(start)||!Number.isSafeInteger(end)||start<0||end<start||end>=stat.size){
          res.writeHead(416,{"Content-Range":"bytes */"+stat.size}).end();return;
        }
        const body=Buffer.allocUnsafe(length),read=await file.read(body,0,length,start);
        if(read.bytesRead!==length){res.writeHead(500).end("Short read");return;}
        requests.range++;requests.bytes+=length;
        res.writeHead(206,{"Content-Type":"application/octet-stream","Content-Length":length,
          "Content-Range":"bytes "+start+"-"+end+"/"+stat.size,"Accept-Ranges":"bytes",
          "Content-Encoding":"identity","ETag":etag,"Cache-Control":"no-store"}).end(body);return;
      }
      const name=path.basename(url.pathname);
      if(allowed.has(name)){
        const body=await fs.readFile(path.join(root,name));
        const type=name.endsWith(".css")?"text/css; charset=utf-8":"text/javascript; charset=utf-8";
        res.writeHead(200,{"Content-Type":type,"Content-Length":body.length,"Cache-Control":"no-store"}).end(body);return;
      }
      res.writeHead(404).end("Not found");
    }catch(e){res.writeHead(500).end(String(e&&e.stack||e));}
  });
  await new Promise((resolve,reject)=>{server.once("error",reject);server.listen(0,"127.0.0.1",resolve);});
  let browser;
  const address=server.address();
  const base="http://127.0.0.1:"+address.port;
  try{
    browser=await webkit.launch({headless:true});
    const context=await browser.newContext({viewport:{width:1024,height:768},deviceScaleFactor:1,serviceWorkers:"block"});
    const common=new URLSearchParams({archiveSha:sha,archiveSize:String(stat.size),z:"10",x:"909",y:"406"});
    const errors=[];
    const onlinePage=await context.newPage();
    onlinePage.on("pageerror",e=>errors.push(String(e)));
    onlinePage.on("console",m=>{if(m.type()==="error")errors.push("console:"+m.text());});
    await onlinePage.goto(base+"/?mode=online&"+common.toString(),{waitUntil:"load"});
    await onlinePage.waitForFunction(()=>window.mapLibreSmokeResult!==undefined,null,{timeout:90000});
    const online=await onlinePage.evaluate(()=>window.mapLibreSmokeResult);
    if(online.status!=="PASS")throw new Error("Online MapLibre rendering failed: "+JSON.stringify(online));
    if(!online.canvasWidth||!online.canvasHeight||online.mapLoaded!==true)throw new Error("MapLibre map was not loaded");
    if(requests.range===0||requests.bytes===0)throw new Error("Online draw caused no PMTiles HTTP range requests");
    await onlinePage.close();

    const onlineRangeCount=requests.range,onlineRangeBytes=requests.bytes;
    const offlinePage=await context.newPage();
    offlinePage.on("pageerror",e=>errors.push(String(e)));
    offlinePage.on("console",m=>{if(m.type()==="error")errors.push("console:"+m.text());});
    const offlineQuery=new URLSearchParams(Object.fromEntries(common.entries()));
    offlineQuery.set("mode","offline");
    await offlinePage.goto(base+"/?"+offlineQuery.toString(),{waitUntil:"load"});
    await offlinePage.waitForFunction(()=>window.mapLibreSmokeResult!==undefined,null,{timeout:90000});
    const offline=await offlinePage.evaluate(()=>window.mapLibreSmokeResult);
    if(offline.status!=="PASS")throw new Error("Offline MapLibre rendering failed: "+JSON.stringify(offline));
    if(requests.range!==onlineRangeCount||requests.bytes!==onlineRangeBytes)throw new Error("Offline MapLibre requested new archive ranges");
    if(offline.canvasWidth!==online.canvasWidth||offline.canvasHeight!==online.canvasHeight)throw new Error("Canvas dimensions differ between runs");
    if(offline.renderedLayers!==online.renderedLayers)throw new Error("Map layer count differs between runs");
    if(errors.length)throw new Error("Browser errors: "+errors.join(" | "));
    console.log(JSON.stringify({
      result:"PASS",
      classification:"real Chiba PMTiles + real MapLibre 5.6.2 + PMTiles Protocol + native WebKit IndexedDB; Linux WebKit, not iPhone Safari",
      webkitVersion:browser.version(),archiveBytes:stat.size,archiveSha256:sha,
      online,offline,serverOnlineRanges:onlineRangeCount,serverOnlineBytes:onlineRangeBytes,
      serverOfflineAdditionalRanges:requests.range-onlineRangeCount,
      serverOfflineAdditionalBytes:requests.bytes-onlineRangeBytes,
      browserErrors:errors
    },null,2));
    await context.close();
  }finally{
    if(browser)await browser.close();
    await file.close();
    await new Promise(resolve=>server.close(resolve));
  }
}
main().catch(e=>{console.error(e&&e.stack||e);process.exitCode=1;});
