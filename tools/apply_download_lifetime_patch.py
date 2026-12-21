#!/usr/bin/env python3
"""Shorten per-file regional download object lifetimes without changing storage format."""
from __future__ import annotations
import argparse
from pathlib import Path

HELPER_MARKER = "async function downloadAndStoreFile(file,region,version,baseBytes,total,signal,onProgress){"

def patch_data_manager(source: str) -> str:
    if HELPER_MARKER in source:
        required=(
            "chunks.length=0;",
            "async function downloadAndStoreFile(file,region,version,baseBytes,total,signal,onProgress){",
            "const stored=await downloadAndStoreFile(file,region,pkg.version,received,total,signal,onProgress);",
            "received+=stored.bytes;",
            "blob=null;",
            "globalThis.performance?.memory?.usedJSHeapSize",
        )
        missing=[x for x in required if x not in source]
        if missing: raise ValueError("partial download lifetime patch: "+", ".join(missing))
        return source
    old_return='''    return new Blob(chunks,{type:file.type||response.headers.get("content-type")||"application/octet-stream"});
  }
  async function download(region,onProgress=()=>{}){'''
    new_return='''    const blob=new Blob(chunks,{type:file.type||response.headers.get("content-type")||"application/octet-stream"});
    // Drop chunk references as soon as the Blob has been constructed.
    chunks.length=0;
    return blob;
  }
  async function downloadAndStoreFile(file,region,version,baseBytes,total,signal,onProgress){
    const now=()=>typeof globalThis.performance!=="undefined"&&globalThis.performance.now?globalThis.performance.now():Date.now();
    const report=(stage,begin,bytes)=>{
      try{
        const jsHeap=globalThis.performance?.memory?.usedJSHeapSize;
        console.debug("[NaviDownloadStage]",{stage,file:file.name,elapsedMs:Math.max(0,now()-begin),bytes,
          jsHeapUsedBytes:Number.isFinite(jsHeap)?jsHeap:null});
      }catch(_){}
    };
    const fetchStart=now();
    const res=await fetch(file.url,{signal,cache:"no-store"});
    if(!res.ok)throw new Error(file.name+" の取得に失敗 ("+res.status+")");
    report("fetch",fetchStart,Number(res.headers.get("content-length"))||null);
    const readStart=now();
    let blob=await readWithProgress(res,file,baseBytes,total,signal,onProgress);
    throwIfAborted(signal);
    report("read-to-blob",readStart,blob.size);
    if(blob.size!==file.bytes)throw new Error(file.name+" のサイズ検証に失敗");
    // WebCrypto digest requires a BufferSource. Keep that extra buffer scoped to this helper.
    if(file.sha256){
      if(typeof crypto === "undefined" || !crypto.subtle)
        throw new Error("SHA-256検証に必要なWeb Crypto APIが利用できません");
      const verifyStart=now();
      let digestInput=await blob.arrayBuffer();
      const digest=await crypto.subtle.digest("SHA-256",digestInput);
      digestInput=null;
      throwIfAborted(signal);
      const hash=[...new Uint8Array(digest)].map(b=>b.toString(16).padStart(2,"0")).join("");
      report("sha256",verifyStart,blob.size);
      if(hash.toLowerCase()!==file.sha256.toLowerCase())throw new Error(file.name+" のSHA-256検証に失敗");
    }
    if(file.name?.toLowerCase().endsWith(".pmtiles")){
      if(!window.pmtiles?.PMTiles || !window.pmtiles?.FileSource)
        throw new Error("PMTiles検証ライブラリが読み込まれていません");
      const archive=new window.pmtiles.PMTiles(new window.pmtiles.FileSource(
        new File([blob],file.name,{type:"application/vnd.pmtiles"})
      ));
      await archive.getHeader();
      throwIfAborted(signal);
    }
    throwIfAborted(signal);
    const key="region:"+region+":"+version+":"+Date.now()+":"+file.key;
    const persistStart=now();
    const bytes=blob.size;
    await putAsset(key,blob,{name:file.name,type:file.type||blob.type,region,version});
    report("indexeddb-asset-commit",persistStart,bytes);
    // The helper scope returns only metadata; Blob/File/ArrayBuffer references do not persist in the loop.
    blob=null;
    return {key,bytes};
  }
  async function download(region,onProgress=()=>{}){'''
    if source.count(old_return)!=1: raise ValueError("unique Blob return/download boundary not found")
    source=source.replace(old_return,new_return,1)
    old_loop='''      for(const file of pkg.files){
        if(signal.aborted)throw new DOMException("Download aborted","AbortError");
        const res=await fetch(file.url,{signal,cache:"no-store"});
        if(!res.ok)throw new Error(file.name+" の取得に失敗 ("+res.status+")");
        const blob=await readWithProgress(res,file,received,total,signal,onProgress);
        throwIfAborted(signal);
        if(blob.size!==file.bytes)throw new Error(file.name+" のサイズ検証に失敗");
        // SHA-256 is applied to compressed JSON indexes; large PMTiles are size-checked
        // and then parsed by the PMTiles reader to avoid a second huge ArrayBuffer allocation.
        if(file.sha256){
          if(typeof crypto === "undefined" || !crypto.subtle)
            throw new Error("SHA-256検証に必要なWeb Crypto APIが利用できません");
          const digest=await crypto.subtle.digest("SHA-256",await blob.arrayBuffer());
          throwIfAborted(signal);
          const hash=[...new Uint8Array(digest)].map(b=>b.toString(16).padStart(2,"0")).join("");
          if(hash.toLowerCase()!==file.sha256.toLowerCase())throw new Error(file.name+" のSHA-256検証に失敗");
        }
        // Validate the PMTiles header while the device is still online. This
        // reads only archive metadata through FileSource, not the full tile data.
        if(file.name?.toLowerCase().endsWith(".pmtiles")){
          if(!window.pmtiles?.PMTiles || !window.pmtiles?.FileSource)
            throw new Error("PMTiles検証ライブラリが読み込まれていません");
          const archive=new window.pmtiles.PMTiles(new window.pmtiles.FileSource(
            new File([blob],file.name,{type:"application/vnd.pmtiles"})
          ));
          await archive.getHeader();
          throwIfAborted(signal);
        }
        throwIfAborted(signal);
        const key="region:"+region+":"+pkg.version+":"+Date.now()+":"+file.key;
        await putAsset(key,blob,{name:file.name,type:file.type||blob.type,region,version:pkg.version});
        completed.push({key,assetKey:file.key});
        received+=blob.size;
      }'''
    new_loop='''      for(const file of pkg.files){
        throwIfAborted(signal);
        const stored=await downloadAndStoreFile(file,region,pkg.version,received,total,signal,onProgress);
        completed.push({key:stored.key,assetKey:file.key});
        received+=stored.bytes;
      }'''
    if source.count(old_loop)!=1: raise ValueError("unique per-file download loop not found")
    source=source.replace(old_loop,new_loop,1)
    return source

def patch_app_dir(app_dir: Path) -> bool:
    path=app_dir/"js"/"data-manager.js"
    if not path.is_file(): raise FileNotFoundError("js/data-manager.js not found")
    old=path.read_text(encoding="utf-8"); new=patch_data_manager(old)
    if new!=old: path.write_text(new,encoding="utf-8",newline="\n")
    return new!=old

def main():
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("--app-dir",type=Path,required=True)
    changed=patch_app_dir(parser.parse_args().app_dir)
    print("Download lifetime patch "+("applied" if changed else "already applied"))
if __name__=="__main__":main()
