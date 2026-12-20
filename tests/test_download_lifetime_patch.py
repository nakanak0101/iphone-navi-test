#!/usr/bin/env python3
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from apply_download_lifetime_patch import patch_data_manager

FIXTURE='''window.NaviDataManager = (() => {
async function readWithProgress(response,file,baseBytes,total,signal,onProgress){
 const reader=response.body.getReader(),chunks=[];
 let size=0;
 try{
  while(true){const {done,value}=await reader.read();if(done)break;chunks.push(value);size+=value.byteLength;}
 }catch(error){try{await reader.cancel()}catch(_){};throw error}
 return new Blob(chunks,{type:file.type||response.headers.get("content-type")||"application/octet-stream"});
}
async function download(region,onProgress=()=>{}){
 let received=0;const completed=[];
 for(const file of pkg.files){
  if(signal.aborted)throw new DOMException("Download aborted","AbortError");
  const res=await fetch(file.url,{signal,cache:"no-store"});
  if(!res.ok)throw new Error(file.name+" の取得に失敗 ("+res.status+")");
  const blob=await readWithProgress(res,file,received,total,signal,onProgress);
  throwIfAborted(signal);
  if(blob.size!==file.bytes)throw new Error(file.name+" のサイズ検証に失敗");
  if(file.sha256){
   if(typeof crypto === "undefined" || !crypto.subtle)throw new Error("SHA");
   const digest=await crypto.subtle.digest("SHA-256",await blob.arrayBuffer());
   throwIfAborted(signal);
   const hash=[...new Uint8Array(digest)].map(b=>b.toString(16).padStart(2,"0")).join("");
   if(hash.toLowerCase()!==file.sha256.toLowerCase())throw new Error("hash");
  }
  if(file.name?.toLowerCase().endsWith(".pmtiles")){
   if(!window.pmtiles?.PMTiles || !window.pmtiles?.FileSource)throw new Error("pmtiles");
   const archive=new window.pmtiles.PMTiles(new window.pmtiles.FileSource(new File([blob],file.name,{type:"application/vnd.pmtiles"})));
   await archive.getHeader();throwIfAborted(signal);
  }
  throwIfAborted(signal);
  const key="region:"+region+":"+pkg.version+":"+Date.now()+":"+file.key;
  await putAsset(key,blob,{name:file.name,type:file.type||blob.type,region,version:pkg.version});
  completed.push({key,assetKey:file.key});received+=blob.size;
 }
}
})();'''

class DownloadLifetimePatchTests(unittest.TestCase):
    def test_per_file_scope_and_blob_release_are_added(self):
        patched=patch_data_manager(FIXTURE)
        self.assertIn("chunks.length=0;",patched)
        self.assertIn("async function downloadAndStoreFile(file,region,version,baseBytes,total,signal,onProgress)",patched)
        self.assertIn("let digestInput=await blob.arrayBuffer()",patched)
        self.assertIn("digestInput=null;",patched)
        self.assertIn("blob=null;",patched)
        self.assertIn("await putAsset(key,blob",patched)
        self.assertIn("const stored=await downloadAndStoreFile",patched)
        self.assertNotIn("const blob=await readWithProgress(res,file,received,total,signal,onProgress)",patched)
        self.assertEqual(patch_data_manager(patched),patched)

    def test_unknown_source_fails_closed(self):
        with self.assertRaises(ValueError): patch_data_manager("async function download(){}")

if __name__=="__main__": unittest.main()
