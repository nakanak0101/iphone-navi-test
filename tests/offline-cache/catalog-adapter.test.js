import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import Adapter from "../../experiments/offline-cache/catalog-adapter.js";

const catalog = JSON.parse(fs.readFileSync(
  new URL("./fixtures/chiba-catalog-20261207.json", import.meta.url), "utf8"
));
const PMTILES_SHA="1fbf8b1614a4cd9976b6983b010ce6a8c57e90b2904d030cd144b73b64281730";
const BASE="https://navi.example/app/";

test("captured Chiba artifact catalog maps exact sizes, versions, and file paths",()=>{
  const manifest=Adapter.normalizeCatalog(catalog,"chiba",{
    baseUrl:BASE,sha256ByKey:{"chiba":PMTILES_SHA}
  });
  assert.equal(manifest.region,"chiba");
  assert.equal(manifest.version,"osm-c904cd5eec-pm-1fbf8b1614");
  assert.deepEqual(manifest.files.map(f=>f.key),[
    "chiba-routing","chiba-poi","chiba-addresses","chiba"
  ]);
  assert.deepEqual(manifest.files.map(f=>f.size),[
    77200937,4802398,502175,98901147
  ]);
  assert.deepEqual(manifest.files.map(f=>f.url),[
    BASE+"data/regions/chiba/chiba-routing.json.gz",
    BASE+"data/regions/chiba/chiba-poi.json.gz",
    BASE+"data/regions/chiba/chiba-addresses.json.gz",
    BASE+"data/regions/chiba/chiba.pmtiles"
  ]);
  assert.equal(manifest.files[3].sha256,PMTILES_SHA);
});

test("captured catalog fails closed until the PMTiles digest is supplied",()=>{
  assert.throws(()=>Adapter.normalizeCatalog(catalog,"chiba",{baseUrl:BASE}),
    /Missing trusted SHA-256 for regional file: chiba/);
});

test("build-generated catalog with PMTiles digest needs no external override",()=>{
  const patched=structuredClone(catalog);
  patched.regions.chiba.files.find(f=>f.key==="chiba").sha256=PMTILES_SHA;
  const manifest=Adapter.normalizeCatalog(patched,"chiba",{baseUrl:BASE});
  assert.equal(manifest.files.length,4);
  assert.equal(manifest.files[3].sha256,PMTILES_SHA);
});

test("planned regions and unsupported catalog schemas fail closed",()=>{
  const withPlanned=structuredClone(catalog);
  withPlanned.regions.kanto={name:"関東全域",status:"planned",message:"準備中"};
  assert.throws(()=>Adapter.normalizeCatalog(withPlanned,"kanto",{baseUrl:BASE}),/準備中/);
  assert.throws(()=>Adapter.normalizeCatalog({...catalog,schemaVersion:2},"chiba",{
    baseUrl:BASE,sha256ByKey:{"chiba":PMTILES_SHA}
  }),/schema/);
});

test("cross-origin URLs, duplicate keys, and malformed sizes are rejected",()=>{
  const crossOrigin=structuredClone(catalog);
  crossOrigin.regions.chiba.files[0].url="https://cdn.example/file.gz";
  assert.throws(()=>Adapter.normalizeCatalog(crossOrigin,"chiba",{
    baseUrl:BASE,sha256ByKey:{"chiba":PMTILES_SHA}
  }),/same-origin/);
  const duplicate=structuredClone(catalog);
  duplicate.regions.chiba.files[1].key="chiba-routing";
  assert.throws(()=>Adapter.normalizeCatalog(duplicate,"chiba",{
    baseUrl:BASE,sha256ByKey:{"chiba":PMTILES_SHA}
  }),/duplicate/);
  const badSize=structuredClone(catalog);
  badSize.regions.chiba.files[0].bytes=1.5;
  assert.throws(()=>Adapter.normalizeCatalog(badSize,"chiba",{
    baseUrl:BASE,sha256ByKey:{"chiba":PMTILES_SHA}
  }),/Invalid/);
});

test("adapter streams each captured catalog entry to the atomic package store",async()=>{
  let seen=null;
  const repository={stageAndCommit:async(manifest,generation,downloadMember,settings)=>{
    seen={manifest,generation,settings};
    const downloaded=[];
    for(const file of manifest.files)downloaded.push(await downloadMember(file,{signal:settings.signal,checkpoint:()=>{}}));
    return {committed:true,downloaded};
  }};
  const fetcher={fetchFile:async(file,context)=>({
    url:context.url,key:file.key,region:context.region,generation:context.generation,
    expectedSize:file.size,expectedSha256:file.sha256
  })};
  const adapter=Adapter.createAdapter({
    repository,fetcher,baseUrl:BASE,sha256ByKey:{"chiba":PMTILES_SHA}
  });
  const result=await adapter.install(catalog,"chiba","generation-chiba-artifact",{expectedActiveGeneration:null});
  assert.equal(result.committed,true);
  assert.equal(seen.generation,"generation-chiba-artifact");
  assert.equal(seen.manifest.files.length,4);
  assert.equal(result.downloaded[3].expectedSize,98901147);
  assert.equal(result.downloaded[3].expectedSha256,PMTILES_SHA);
});
