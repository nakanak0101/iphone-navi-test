#!/usr/bin/env node
"use strict";

const http = require("node:http");
const fs = require("node:fs/promises");
const { createReadStream } = require("node:fs");
const path = require("node:path");
const { webkit } = require("playwright");

function mime(filePath) {
  const ext = path.extname(filePath).toLowerCase();
  return ({
    ".js":"text/javascript; charset=utf-8",
    ".css":"text/css; charset=utf-8",
    ".html":"text/html; charset=utf-8",
    ".json":"application/json",
    ".webmanifest":"application/manifest+json",
    ".pbf":"application/x-protobuf",
    ".png":"image/png",
    ".svg":"image/svg+xml",
    ".woff":"font/woff",
    ".woff2":"font/woff2"
  })[ext] || "application/octet-stream";
}

function makeSeedPage() {
  return [
    "<!doctype html><html lang=\"ja\"><meta charset=\"utf-8\"><title>Seed stored Chiba PMTiles</title><body>Seeding IndexedDB...",
    "<script>",
    "(async function(){",
    "  const result={status:'RUNNING',stage:'start'};",
    "  try {",
    "    result.stage='fetch-pmtiles';",
    "    const response=await fetch('/data/regions/chiba/chiba.pmtiles',{cache:'no-store'});",
    "    if(!response.ok)throw new Error('Chiba PMTiles seed fetch failed: '+response.status);",
    "    result.stage='read-pmtiles-blob';",
    "    const tileBlob=await response.blob();",
    "    if(tileBlob.size<=0)throw new Error('Chiba PMTiles seed Blob is empty');",
    "    const routing={schemaVersion:2,region:'chiba',metadata:{},nodes:{},edges:[],turnRestrictions:[]};",
    "    result.stage='open-indexeddb';",
    "    const db=await new Promise((resolve,reject)=>{",
    "      const request=indexedDB.open('iphone-navi',2);",
    "      request.onupgradeneeded=()=>{if(!request.result.objectStoreNames.contains('assets'))request.result.createObjectStore('assets');};",
    "      request.onsuccess=()=>resolve(request.result);",
    "      request.onerror=()=>reject(request.error||new Error('IndexedDB open failed'));",
    "    });",
    "    result.stage='prepare-manifest';",
    "    const keys={",
    "      chiba:'smoke:chiba:pmtiles',",
    "      'chiba-routing':'smoke:chiba:routing',",
    "      'chiba-poi':'smoke:chiba:poi',",
    "      'chiba-addresses':'smoke:chiba:addresses'",
    "    };",
    "    result.stage='write-indexeddb-pmtiles-blob';",
    "    await new Promise((resolve,reject)=>{",
    "      const tx=db.transaction('assets','readwrite');",
    "      tx.objectStore('assets').put(tileBlob,keys.chiba);",
    "      tx.oncomplete=resolve;",
    "      tx.onerror=()=>reject(tx.error||new Error('IndexedDB PMTiles Blob transaction failed'));",
    "      tx.onabort=()=>reject(tx.error||new Error('IndexedDB PMTiles Blob transaction aborted'));",
    "    });",
    "    result.stage='write-indexeddb-supporting-assets';",
    "    await new Promise((resolve,reject)=>{",
    "      const tx=db.transaction('assets','readwrite');",
    "      const store=tx.objectStore('assets');",
    "      store.put(new Blob([JSON.stringify(routing)],{type:'application/json'}),keys['chiba-routing']);",
    "      store.put(new Blob(['[]'],{type:'application/json'}),keys['chiba-poi']);",
    "      store.put(new Blob(['[]'],{type:'application/json'}),keys['chiba-addresses']);",
    "      store.put({region:'chiba',version:'webkit-app-smoke',installedAt:Date.now(),files:Object.values(keys),assets:keys},'region:chiba:manifest');",
    "      tx.oncomplete=resolve;",
    "      tx.onerror=()=>reject(tx.error||new Error('IndexedDB supporting assets transaction failed'));",
    "      tx.onabort=()=>reject(tx.error||new Error('IndexedDB supporting assets transaction aborted'));",
    "    });",
    "    result.stage='verify-commit';",
    "    db.close();",
    "    result.status='PASS';",
    "    result.pmtilesBytes=tileBlob.size;",
    "    result.assetKeys=Object.keys(keys);",
    "    window.smokeSeedResult=result;",
    "    document.body.textContent=JSON.stringify(result);",
    "  } catch(error) {",
    "    result.status='FAIL'; result.error={name:error&&error.name||'Error',message:error&&error.message||String(error),stack:error&&error.stack||null,stage:result.stage};",
    "    window.smokeSeedResult=result;",
    "    document.body.textContent=JSON.stringify(result);",
    "  }",
    "})();",
    "</script></body></html>"
  ].join("");
}

function instrumentIndexHtml(html) {
  const marker = '<script src="js/maplibre-adapter.js"></script>';
  if (!html.includes(marker)) throw new Error("Actual app index.html does not load js/maplibre-adapter.js");
  const instrumentation = [
    "<script>",
    "(function(){",
    "  window.__appMapLibreSmoke={map:null,errors:[],fileSourceCount:0,idle:false};",
    "  const OriginalFileSource=window.pmtiles.FileSource;",
    "  window.pmtiles.FileSource=new Proxy(OriginalFileSource,{",
    "    construct(target,args,newTarget){",
    "      window.__appMapLibreSmoke.fileSourceCount++;",
    "      return Reflect.construct(target,args,newTarget);",
    "    }",
    "  });",
    "  const OriginalMap=window.maplibregl.Map;",
    "  window.maplibregl.Map=new Proxy(OriginalMap,{",
    "    construct(target,args,newTarget){",
    "      const map=Reflect.construct(target,args,newTarget);",
    "      window.__appMapLibreSmoke.map=map;",
    "      map.on('error',event=>{",
    "        const error=event&&event.error;",
    "        window.__appMapLibreSmoke.errors.push({",
    "          message:String(error&&error.message||error||'MapLibre error'),",
    "          sourceId:event&&event.sourceId||null,",
    "          sourceType:event&&event.sourceType||null",
    "        });",
    "      });",
    "      map.once('idle',()=>{window.__appMapLibreSmoke.idle=true;});",
    "      return map;",
    "    }",
    "  });",
    "})();",
    "</script>"
  ].join("");
  return html.replace(marker,instrumentation+marker);
}

async function streamFile(res,filePath,contentType) {
  const stat=await fs.stat(filePath);
  res.writeHead(200,{
    "Content-Type":contentType||mime(filePath),
    "Content-Length":stat.size,
    "Cache-Control":"no-store"
  });
  await new Promise((resolve,reject)=>{
    const stream=createReadStream(filePath);
    stream.on("error",reject);
    res.on("close",resolve);
    stream.on("end",resolve);
    stream.pipe(res);
  });
}

async function main() {
  const artifactRootArg=process.argv[2];
  if(!artifactRootArg)throw new Error("Usage: node app-maplibre-blob-webkit-smoke.cjs <artifact-root>");
  const artifactRoot=path.resolve(artifactRootArg);
  const pmtilesPath=path.join(artifactRoot,"data/regions/chiba/chiba.pmtiles");
  const indexPath=path.join(artifactRoot,"index.html");
  const pmtilesStat=await fs.stat(pmtilesPath);
  const indexHtml=instrumentIndexHtml(await fs.readFile(indexPath,"utf8"));
  let blockPmtilesAsset=false;
  let blockedPmtilesRequests=0;
  let seededPmtilesRequests=0;
  let browser;

  const server=http.createServer(async(req,res)=>{
    try{
      const url=new URL(req.url,"http://127.0.0.1");
      if(req.method!=="GET"){res.writeHead(405).end();return;}
      if(url.pathname==="/_smoke/seed.html"){
        const body=makeSeedPage();
        res.writeHead(200,{"Content-Type":"text/html; charset=utf-8","Content-Length":Buffer.byteLength(body),"Cache-Control":"no-store"});
        res.end(body);
        return;
      }
      if(url.pathname==="/index.html"){
        res.writeHead(200,{"Content-Type":"text/html; charset=utf-8","Content-Length":Buffer.byteLength(indexHtml),"Cache-Control":"no-store"});
        res.end(indexHtml);
        return;
      }
      if(url.pathname==="/data/regions/chiba/chiba.pmtiles"){
        if(blockPmtilesAsset){
          blockedPmtilesRequests++;
          res.writeHead(503,{"Cache-Control":"no-store"}).end("Production app must restore the PMTiles Blob from IndexedDB");
          return;
        }
        seededPmtilesRequests++;
        await streamFile(res,pmtilesPath,"application/vnd.pmtiles");
        return;
      }
      const relative=decodeURIComponent(url.pathname.replace(/^\/+/,""));
      const candidate=path.resolve(artifactRoot,relative);
      if(!candidate.startsWith(artifactRoot+path.sep)){
        res.writeHead(403).end("Path traversal rejected");
        return;
      }
      try{await streamFile(res,candidate);}
      catch(error){
        if(error.code==="ENOENT"||error.code==="EISDIR"){res.writeHead(404).end("Asset not found");}
        else throw error;
      }
    }catch(error){
      if(!res.headersSent)res.writeHead(500);
      res.end(String(error&&error.stack||error));
    }
  });

  await new Promise((resolve,reject)=>{
    server.once("error",reject);
    server.listen(0,"127.0.0.1",resolve);
  });
  const address=server.address();
  const baseUrl="http://127.0.0.1:"+address.port;

  try{
    browser=await webkit.launch({headless:true});
    const context=await browser.newContext({
      viewport:{width:1280,height:720},
      deviceScaleFactor:1,
      serviceWorkers:"block"
    });

    const seedPage=await context.newPage();
    const seedErrors=[];
    seedPage.on("pageerror",error=>seedErrors.push(String(error)));
    await seedPage.goto(baseUrl+"/_smoke/seed.html",{waitUntil:"load"});
    await seedPage.waitForFunction(()=>window.smokeSeedResult!==undefined,null,{timeout:120000});
    const seed=await seedPage.evaluate(()=>window.smokeSeedResult);
    if(seed.status!=="PASS")throw new Error("Failed to seed production app IndexedDB: "+JSON.stringify(seed));
    if(seed.pmtilesBytes!==pmtilesStat.size)throw new Error("Seeded PMTiles Blob size differs from artifact");
    if(seededPmtilesRequests!==1)throw new Error("Expected exactly one initial PMTiles Blob seed request");
    await seedPage.close();

    blockPmtilesAsset=true;
    const appPage=await context.newPage();
    const pageErrors=[];
    const consoleErrors=[];
    appPage.on("pageerror",error=>pageErrors.push(String(error)));
    appPage.on("console",message=>{if(message.type()==="error")consoleErrors.push(message.text());});
    await appPage.goto(baseUrl+"/index.html",{waitUntil:"load"});
    await appPage.waitForFunction(
      ()=>window.NaviMapLibre?.isReady?.()===true&&window.__appMapLibreSmoke?.map,
      null,{timeout:120000}
    );
    await appPage.waitForFunction(()=>window.__appMapLibreSmoke?.idle===true,null,{timeout:90000});

    const report=await appPage.evaluate(()=>{
      const smoke=window.__appMapLibreSmoke;
      const map=smoke&&smoke.map;
      if(!map)throw new Error("Production maplibregl.Map constructor was not observed");
      const canvas=map.getCanvas();
      const gl=canvas.getContext("webgl2")||canvas.getContext("webgl");
      if(!gl)throw new Error("Production MapLibre WebGL context is unavailable");
      const sampleWidth=Math.min(canvas.width,480);
      const sampleHeight=Math.min(canvas.height,480);
      const pixels=new Uint8Array(sampleWidth*sampleHeight*4);
      gl.readPixels(0,0,sampleWidth,sampleHeight,gl.RGBA,gl.UNSIGNED_BYTE,pixels);
      let nonClearPixels=0;
      for(let i=0;i<pixels.length;i+=4)if(pixels[i]||pixels[i+1]||pixels[i+2])nonClearPixels++;
      const style=map.getStyle();
      const features=map.queryRenderedFeatures();
      const manifestState=document.getElementById("mapLegend")?.textContent||"";
      return {
        status:"PASS",
        adapter:"actual js/maplibre-adapter.js",
        storage:"actual NaviDataManager IndexedDB blob restore",
        protocol:"actual PMTiles FileSource + Protocol + pmtiles://chiba.pmtiles",
        naviMapLibreReady:window.NaviMapLibre.isReady(),
        fileSourceCount:smoke.fileSourceCount,
        mapLoaded:map.loaded(),
        mapIdle:smoke.idle,
        mapVisible:document.getElementById("mapLibre")?.hidden===false,
        fallbackCanvasHidden:getComputedStyle(document.getElementById("mapCanvas")).visibility==="hidden",
        startupLegend:manifestState,
        sourceUrl:style.sources?.offline?.url||null,
        layerCount:style.layers?.length||0,
        renderedFeatureCount:features.length,
        canvasWidth:canvas.width,
        canvasHeight:canvas.height,
        nonClearPixels,
        mapErrors:smoke.errors
      };
    });

    if(report.naviMapLibreReady!==true)throw new Error("Production NaviMapLibre did not reach ready state");
    if(report.fileSourceCount!==1)throw new Error("Production adapter did not construct exactly one PMTiles FileSource");
    if(report.mapLoaded!==true||report.mapIdle!==true)throw new Error("Production MapLibre map did not reach loaded/idle state");
    if(report.mapVisible!==true||report.fallbackCanvasHidden!==true)throw new Error("Production app did not switch from fallback canvas to MapLibre container");
    if(report.sourceUrl!=="pmtiles://chiba.pmtiles")throw new Error("Production app PMTiles source URL does not match the registered archive key");
    if(report.renderedFeatureCount<=0)throw new Error("Production app MapLibre rendered no vector features");
    if(report.nonClearPixels<=0)throw new Error("Production app WebGL canvas contains no map pixels");
    if(report.mapErrors.length)throw new Error("Production app MapLibre errors: "+JSON.stringify(report.mapErrors));
    if(pageErrors.length)throw new Error("Production app page errors: "+pageErrors.join(" | "));
    if(blockedPmtilesRequests!==0)throw new Error("Production app attempted to refetch the PMTiles archive instead of restoring from IndexedDB");
    if(!report.startupLegend.includes("OSM道路データ"))throw new Error("Production app did not complete its saved Chiba region restore");

    console.log(JSON.stringify({
      result:"PASS",
      classification:"real PR #2 Chiba artifact + actual production index.html/app.js/maplibre-adapter.js + actual DataManager IndexedDB restoration + PMTiles FileSource + Playwright Linux WebKit; not iPhone Safari",
      artifactBytes:pmtilesStat.size,
      seedBlobBytes:seed.pmtilesBytes,
      seedPmtilesRequests:seededPmtilesRequests,
      postSeedPmtilesRequests:blockedPmtilesRequests,
      report,
      pageErrors,
      consoleErrors
    },null,2));
    await appPage.close();
    await context.close();
  }finally{
    if(browser)await browser.close();
    await new Promise(resolve=>server.close(resolve));
  }
}

main().catch(error=>{
  console.error(error&&error.stack||error);
  process.exitCode=1;
});
