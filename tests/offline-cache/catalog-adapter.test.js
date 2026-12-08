import assert from "node:assert/strict";
import test from "node:test";
import Adapter from "../../experiments/offline-cache/catalog-adapter.js";

const SHA="a".repeat(64);
const catalog={
  schemaVersion:1,
  regions:{
    chiba:{
      region:"chiba",name:"千葉県",status:"ready",version:"osm-test",
      files:[
        {key:"chiba-routing",name:"chiba-routing.json.gz",url:"./data/regions/chiba/chiba-routing.json.gz",bytes:100,type:"application/gzip",sha256:SHA},
        {key:"chiba-poi",name:"chiba-poi.json.gz",url:"./data/regions/chiba/chiba-poi.json.gz",bytes:20,type:"application/gzip",sha256:SHA},
        {key:"chiba-map",name:"chiba.pmtiles",url:"./data/regions/chiba/chiba.pmtiles",bytes:200,type:"application/vnd.pmtiles"}
      ]
    },
    kanto:{name:"関東",status:"planned",message:"準備中"}
  }
};

test("catalog adapter maps actual catalog entries to strict package-store manifest",()=>{
  const manifest=Adapter.normalizeCatalog(catalog,"chiba",{
    baseUrl:"https://navi.example/app/index.html",
    sha256ByKey:{"chiba-map":SHA}
  });
  assert.equal(manifest.region,"chiba");
  assert.equal(manifest.version,"osm-test");
  assert.deepEqual(manifest.files.map(f=>f.key),["chiba-routing","chiba-poi","chiba-map"]);
  assert.equal(manifest.files[0].size,100);
  assert.equal(manifest.files[0].url,"https://navi.example/app/data/regions/chiba/chiba-routing.json.gz");
  assert.equal(manifest.files[2].sha256,SHA);
});

test("planned regions and unsupported catalog schemas fail closed",()=>{
  assert.throws(()=>Adapter.normalizeCatalog(catalog,"kanto",{baseUrl:"https://navi.example/"}),/not ready|準備中/);
  assert.throws(()=>Adapter.normalizeCatalog({...catalog,schemaVersion:2},"chiba",{baseUrl:"https://navi.example/"}),/schema/);
});

test("missing manifest SHA-256 is rejected instead of silently disabling integrity",()=>{
  assert.throws(()=>Adapter.normalizeCatalog(catalog,"chiba",{baseUrl:"https://navi.example/"}),/Missing trusted SHA-256.*chiba-map/);
});

test("cross-origin URLs, duplicate keys, and malformed sizes are rejected",()=>{
  const crossOrigin=structuredClone(catalog);
  crossOrigin.regions.chiba.files[0].url="https://cdn.example/file.gz";
  assert.throws(()=>Adapter.normalizeCatalog(crossOrigin,"chiba",{
    baseUrl:"https://navi.example/",sha256ByKey:{"chiba-map":SHA}
  }),/same-origin/);
  const duplicate=structuredClone(catalog);
  duplicate.regions.chiba.files[1].key="chiba-routing";
  assert.throws(()=>Adapter.normalizeCatalog(duplicate,"chiba",{
    baseUrl:"https://navi.example/",sha256ByKey:{"chiba-map":SHA}
  }),/duplicate/);
  const badSize=structuredClone(catalog);
  badSize.regions.chiba.files[0].bytes=1.5;
  assert.throws(()=>Adapter.normalizeCatalog(badSize,"chiba",{
    baseUrl:"https://navi.example/",sha256ByKey:{"chiba-map":SHA}
  }),/Invalid/);
});

test("adapter passes normalized manifest and resumable downloader into atomic store",async()=>{
  let seen=null;
  const repository={stageAndCommit:async(manifest,generation,downloadMember,settings)=>{
    seen={manifest,generation,settings};
    const bytes=await downloadMember(manifest.files[0],{signal:settings.signal,checkpoint:()=>{}});
    return {committed:true,bytes};
  }};
  const fetcher={fetchFile:async(file,context)=>({url:context.url,key:file.key,region:context.region,generation:context.generation})};
  const adapter=Adapter.createAdapter({
    repository,fetcher,baseUrl:"https://navi.example/app/",
    sha256ByKey:{"chiba-map":SHA}
  });
  const result=await adapter.install(catalog,"chiba","generation-1",{expectedActiveGeneration:null});
  assert.equal(result.committed,true);
  assert.equal(seen.generation,"generation-1");
  assert.equal(seen.manifest.files.length,3);
  assert.equal(result.bytes.url,"https://navi.example/app/data/regions/chiba/chiba-routing.json.gz");
});
