#!/usr/bin/env python3
"""Store PMTiles as verified IndexedDB chunks and expose a range-readable source."""
from __future__ import annotations
import argparse
from pathlib import Path
import sys

HELPERS = r'''  async function getStoredValue(key){
    const db=await openDB();
    return new Promise((resolve,reject)=>{
      const req=db.transaction(STORE).objectStore(STORE).get(key);
      req.onsuccess=()=>resolve(req.result);req.onerror=()=>reject(req.error);
    });
  }
  async function putPMTilesChunk(key,index,chunk,file,storedBytes,openDatabase=openDB){
    const db=await openDatabase();
    return new Promise((resolve,reject)=>{
      const tx=db.transaction(STORE,"readwrite"),store=tx.objectStore(STORE);
      const record={kind:"pmtiles-chunks",name:file.name,type:file.type||"application/vnd.pmtiles",
        region:file.region,version:file.version,bytes:file.bytes,chunkBytes:file.sha256ChunkBytes,
        chunkCount:index+1,storedBytes,createdAt:file.stageCreatedAt||Date.now(),sha256Chunks:file.sha256Chunks};
      store.put(chunk,key+":chunk:"+index);
      store.put(record,key);
      store.put({name:file.name,type:record.type,region:file.region,version:file.version,kind:record.kind},key+":meta");
      tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error||new Error("PMTilesチャンク保存に失敗"));
    });
  }
  async function streamPMTilesResponse(response,file,key,baseBytes,total,signal,onProgress,writeChunk=putPMTilesChunk){
    const chunkBytes=file.sha256ChunkBytes,hashes=file.sha256Chunks;
    if(!Number.isSafeInteger(chunkBytes)||chunkBytes<65536||chunkBytes>16777216||!Array.isArray(hashes))
      throw new Error(file.name+" の分割SHA-256情報が不正です");
    const expectedCount=Math.ceil(file.bytes/chunkBytes);
    if(hashes.length!==expectedCount)throw new Error(file.name+" の分割SHA-256一覧が不正です");
    if(!response.body?.getReader)throw new Error("このSafariではPMTilesのストリーム保存を利用できません。対応ブラウザーで再試行してください");
    if(typeof crypto==="undefined"||!crypto.subtle)throw new Error("SHA-256検証に必要なWeb Crypto APIが利用できません");
    const reader=response.body.getReader();
    let buffer=new Uint8Array(chunkBytes),filled=0,received=0,index=0;
    async function commitChunk(){
      const chunk=buffer.slice(0,filled);
      const digest=await crypto.subtle.digest("SHA-256",chunk);
      throwIfAborted(signal);
      const actual=[...new Uint8Array(digest)].map(b=>b.toString(16).padStart(2,"0")).join("");
      if(actual.toLowerCase()!==hashes[index].toLowerCase())
        throw new Error(file.name+" の分割SHA-256検証に失敗 (chunk "+index+")");
      await writeChunk(key,index,chunk,file,received);
      index++;filled=0;buffer=new Uint8Array(chunkBytes);
      onProgress({received:baseBytes+received,total,percent:total?Math.min(100,(baseBytes+received)/total*100):0,file:file.name});
    }
    try{
      while(true){
        throwIfAborted(signal);
        const {done,value}=await reader.read();
        throwIfAborted(signal);
        if(done)break;
        if(!value||!Number.isSafeInteger(value.byteLength))throw new Error(file.name+" の受信チャンクが不正です");
        if(received+value.byteLength>file.bytes)throw new Error(file.name+" の受信サイズが定義を超えています");
        let offset=0;
        while(offset<value.byteLength){
          const take=Math.min(chunkBytes-filled,value.byteLength-offset);
          buffer.set(value.subarray(offset,offset+take),filled);
          offset+=take;filled+=take;received+=take;
          if(filled===chunkBytes||received===file.bytes)await commitChunk();
        }
      }
      throwIfAborted(signal);
      if(received!==file.bytes)throw new Error(file.name+" のサイズ検証に失敗 ("+received+" / "+file.bytes+")");
      if(filled!==0||index!==expectedCount)throw new Error(file.name+" の分割保存が完了していません");
      return {bytes:received,chunks:index};
    }catch(error){
      try{await reader.cancel()}catch(_){}
      throw error;
    }
  }
  function createChunkedPMTilesSource(storageKey,record,readChunk=getStoredValue){
    if(!record||record.kind!=="pmtiles-chunks"||!Number.isSafeInteger(record.bytes)||
       !Number.isSafeInteger(record.chunkBytes)||record.chunkBytes<65536||record.chunkBytes>16777216||
       !Number.isSafeInteger(record.chunkCount)||record.chunkCount!==Math.ceil(record.bytes/record.chunkBytes)||
       !Array.isArray(record.sha256Chunks)||record.sha256Chunks.length!==record.chunkCount||
       record.sha256Chunks.some(hash=>typeof hash!=="string"||! /^[a-f0-9]{64}$/i.test(hash)))
      throw new Error("保存済みPMTilesチャンクのメタデータが不正です");
    let cachedIndex=-1,cachedBytes=null;
    const verified=new Set();
    return {
      getKey(){return "navi-idb-"+encodeURIComponent(storageKey)},
      async getBytes(offset,length,signal){
        if(!Number.isSafeInteger(offset)||offset<0||!Number.isSafeInteger(length)||length<0||offset+length>record.bytes)
          throw new Error("PMTilesの読み出し範囲が不正です");
        if(signal?.aborted)throw new DOMException("Download aborted","AbortError");
        const output=new Uint8Array(length);
        let cursor=offset,written=0;
        while(written<length){
          if(signal?.aborted)throw new DOMException("Download aborted","AbortError");
          const index=Math.floor(cursor/record.chunkBytes);
          if(index>=record.chunkCount)throw new Error("PMTilesチャンクが不足しています ("+index+")");
          let bytes;
          if(index===cachedIndex&&cachedBytes){
            bytes=cachedBytes;
          }else{
            const stored=await readChunk(storageKey+":chunk:"+index);
            if(!stored)throw new Error("PMTilesチャンクを読み出せません ("+index+")");
            bytes=ArrayBuffer.isView(stored)?new Uint8Array(stored.buffer,stored.byteOffset,stored.byteLength):new Uint8Array(stored);
            const expectedLength=Math.min(record.chunkBytes,record.bytes-index*record.chunkBytes);
            if(bytes.byteLength!==expectedLength)throw new Error("PMTilesチャンク長が不正です ("+index+")");
            if(!verified.has(index)){
              const digest=await crypto.subtle.digest("SHA-256",bytes);
              const actual=[...new Uint8Array(digest)].map(b=>b.toString(16).padStart(2,"0")).join("");
              if(actual.toLowerCase()!==record.sha256Chunks[index].toLowerCase())
                throw new Error("保存済みPMTilesチャンクのSHA-256検証に失敗 ("+index+")");
              verified.add(index);
            }
            cachedIndex=index;cachedBytes=bytes;
          }
          const within=cursor%record.chunkBytes;
          const take=Math.min(length-written,bytes.byteLength-within);
          if(take<=0)throw new Error("PMTilesチャンク長が不正です ("+index+")");
          output.set(bytes.subarray(within,within+take),written);
          cursor+=take;written+=take;
        }
        return {data:output.buffer};
      }
    };
  }
  function createPMTilesSourceFromRecord(region,storageKey,record,readChunk=getStoredValue){
    if(!record)return null;
    if(record.kind==="pmtiles-chunks")return createChunkedPMTilesSource(storageKey,record,readChunk);
    if(typeof Blob!=="undefined"&&record instanceof Blob){
      if(!window.pmtiles?.FileSource)throw new Error("PMTiles検証ライブラリが読み込まれていません");
      return new window.pmtiles.FileSource(new File([record],region+".pmtiles",{type:"application/vnd.pmtiles"}));
    }
    return null;
  }
  async function getPMTilesSource(region,key){
    if(!REGION_KEYS.includes(region))throw new Error("未対応の地域です");
    const manifest=await installed(region);
    const storageKey=manifest?.assets?.[key]||("region:"+region+":"+key);
    const record=await getStoredValue(storageKey);
    return createPMTilesSourceFromRecord(region,storageKey,record);
  }
  async function cleanupAbandonedPMTilesStages(maxAgeMs=86400000,openDatabase=openDB,readManifest=installed,removeKeys=deleteKeys,readValue=getStoredValue){
    const db=await openDatabase();
    const keys=await new Promise((resolve,reject)=>{
      const store=db.transaction(STORE).objectStore(STORE);
      if(typeof store.getAllKeys!=="function"){resolve([]);return;}
      const req=store.getAllKeys();req.onsuccess=()=>resolve(req.result||[]);req.onerror=()=>reject(req.error);
    });
    const referenced=new Set();
    for(const region of REGION_KEYS){
      const manifest=await readManifest(region);
      for(const key of manifest?.files||[])referenced.add(key);
    }
    const cutoff=Date.now()-maxAgeMs,stale=[];
    for(const key of keys){
      if(typeof key!=="string"||!key.startsWith("region:")||key.includes(":chunk:")||key.endsWith(":meta")||referenced.has(key))continue;
      const record=await readValue(key);
      if(record?.kind==="pmtiles-chunks"&&Number.isFinite(record.createdAt)&&record.createdAt<cutoff)stale.push(key);
    }
    if(stale.length)await removeKeys(stale);
    return stale.length;
  }
  if(window.__NAVI_TEST__===true)window.__NAVI_PM_STREAM_TEST__={streamPMTilesResponse,putPMTilesChunk,createChunkedPMTilesSource,createPMTilesSourceFromRecord,cleanupAbandonedPMTilesStages,deleteKeys};
'''


def patch_delete_keys(source: str) -> str:
    if '  async function deleteKeys(keys,openDatabase=openDB){' in source and 'const prefix=key+":chunk:";' in source:
        return source
    start = source.find("  async function deleteKeys(keys){")
    end = source.find("  async function readWithProgress(", start)
    if start < 0 or end < 0:
        raise ValueError("Expected deleteKeys/readWithProgress section")
    replacement = '''  async function deleteKeys(keys,openDatabase=openDB){
    if(!Array.isArray(keys)||!keys.length)return;
    const db=await openDatabase();
    await new Promise((resolve,reject)=>{
      const tx=db.transaction(STORE,"readwrite"),store=tx.objectStore(STORE);
      if(typeof store.getAllKeys==="function"){
        const req=store.getAllKeys();
        req.onsuccess=()=>{
          const existingKeys=req.result||[];
          for(const key of keys){
            const prefix=key+":chunk:";
            for(const storedKey of existingKeys)
              if(typeof storedKey==="string"&&storedKey.startsWith(prefix))store.delete(storedKey);
            store.delete(key);store.delete(key+":meta");
          }
        };
        req.onerror=()=>reject(req.error);
      }else{
        for(const key of keys){
          const req=store.get(key);
          req.onsuccess=()=>{
            const record=req.result;
            if(record?.kind==="pmtiles-chunks"&&Number.isSafeInteger(record.chunkCount)&&
               record.chunkCount>=0&&record.chunkCount<=65536)
              for(let index=0;index<record.chunkCount;index++)store.delete(key+":chunk:"+index);
            store.delete(key);store.delete(key+":meta");
          };
          req.onerror=()=>reject(req.error);
        }
      }
      tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error||new Error("削除処理に失敗"));
    });
  }
'''
    return source[:start] + replacement + source[end:]


def patch_download_loop(source: str) -> str:
    start = source.find('        const res=await fetch(file.url,{signal,cache:"no-store"});')
    end_marker = "        received+=blob.size;"
    end = source.find(end_marker, start)
    if start < 0 or end < 0:
        raise ValueError("Expected download loop fetch-through-received block")
    end += len(end_marker)
    replacement = '''        const res=await fetch(file.url,{signal,cache:"no-store"});
        if(!res.ok)throw new Error(file.name+" の取得に失敗 ("+res.status+")");
        const isPMTiles=file.name?.toLowerCase().endsWith(".pmtiles")===true;
        const key="region:"+region+":"+pkg.version+":"+Date.now()+":"+file.key;
        if(isPMTiles){
          if(!window.pmtiles?.PMTiles)throw new Error("PMTiles検証ライブラリが読み込まれていません");
          completed.push({key,assetKey:file.key});
          const fileInfo={...file,region,version:pkg.version,stageCreatedAt:Date.now()};
          await streamPMTilesResponse(res,fileInfo,key,received,total,signal,onProgress);
          const storedRecord=await getStoredValue(key);
          const source=createChunkedPMTilesSource(key,storedRecord);
          const archive=new window.pmtiles.PMTiles(source);
          await archive.getHeader();
          throwIfAborted(signal);
          received+=file.bytes;
          continue;
        }
        const blob=await readWithProgress(res,file,received,total,signal,onProgress);
        throwIfAborted(signal);
        if(blob.size!==file.bytes)throw new Error(file.name+" のサイズ検証に失敗");
        if(file.sha256){
          if(typeof crypto==="undefined" || !crypto.subtle)
            throw new Error("SHA-256検証に必要なWeb Crypto APIが利用できません");
          const digest=await crypto.subtle.digest("SHA-256",await blob.arrayBuffer());
          throwIfAborted(signal);
          const hash=[...new Uint8Array(digest)].map(b=>b.toString(16).padStart(2,"0")).join("");
          if(hash.toLowerCase()!==file.sha256.toLowerCase())throw new Error(file.name+" のSHA-256検証に失敗");
        }
        throwIfAborted(signal);
        await putAsset(key,blob,{name:file.name,type:file.type||blob.type,region,version:pkg.version});
        completed.push({key,assetKey:file.key});
        received+=blob.size;'''
    return source[:start] + replacement + source[end:]


def patch_remove(source: str) -> str:
    old = """  async function remove(region){
    if(!REGION_KEYS.includes(region))throw new Error("未対応の地域です");
    if(activeDownload?.region===region)throw new Error("ダウンロード中の地域データは削除できません。先に中止してください");
    const db=await openDB();
    await new Promise((resolve,reject)=>{
      const tx=db.transaction(STORE,"readwrite"),store=tx.objectStore(STORE),req=store.get("region:"+region+":manifest");
      req.onsuccess=()=>{
        const manifest=req.result;
        if(manifest?.files)manifest.files.forEach(k=>{store.delete(k);store.delete(k+":meta")});
        store.delete("region:"+region+":manifest");
      };
      tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error||new Error("削除処理に失敗"));
    });
  }"""
    new = """  async function remove(region){
    if(!REGION_KEYS.includes(region))throw new Error("未対応の地域です");
    if(activeDownload?.region===region)throw new Error("ダウンロード中の地域データは削除できません。先に中止してください");
    const manifest=await installed(region);
    if(manifest?.files)await deleteKeys(manifest.files);
    await transaction("readwrite",store=>store.delete("region:"+region+":manifest"));
  }"""
    if "const manifest=await installed(region);" in source:
        if "await deleteKeys(manifest.files);" not in source:
            raise ValueError("PMTiles chunk cleanup was not integrated into remove()")
        return source
    if source.count(old) != 1:
        raise ValueError("Expected exactly one remove-region storage block")
    return source.replace(old, new, 1)


def patch_data_manager(source: str) -> str:
    marker = "async function streamPMTilesResponse(response,file,key,baseBytes,total,signal,onProgress,writeChunk=putPMTilesChunk)"
    if marker in source:
        for required in ("function createChunkedPMTilesSource(storageKey,record,readChunk=getStoredValue)",
                         "function createPMTilesSourceFromRecord(region,storageKey,record,readChunk=getStoredValue)",
                         "async function getPMTilesSource(region,key)",
                         "await streamPMTilesResponse(res,fileInfo,key,received,total,signal,onProgress)",
                         'record?.kind==="pmtiles-chunks"',
                         "await deleteKeys(manifest.files);",
                         "cleanupAbandonedPMTilesStages().catch(()=>0)"):
            if required not in source:
                raise ValueError("PMTiles streaming patch is incomplete: " + required)
        return source
    if "async function verifyPMTilesChunks(blob, file, signal" not in source:
        raise ValueError("Apply the existing PMTiles chunk-verification patch first")
    patched = patch_delete_keys(source)
    patched = patch_remove(patched)
    anchor = "  async function download(region,onProgress=()=>{}){"
    if patched.count(anchor) != 1:
        raise ValueError("Expected exactly one download function anchor")
    patched = patched.replace(anchor, HELPERS + "\n" + anchor, 1)
    patched = patch_download_loop(patched)
    cleanup_anchor = "    try{\n      previousManifest=await installed(region);"
    cleanup_replacement = "    try{\n      await cleanupAbandonedPMTilesStages().catch(()=>0);\n      previousManifest=await installed(region);"
    if patched.count(cleanup_anchor) != 1:
        raise ValueError("Expected exactly one download preflight/start anchor")
    patched = patched.replace(cleanup_anchor, cleanup_replacement, 1)
    export_old = "return {download,cancel,remove,installed,getAsset,storageEstimate,formatBytes,getCatalog};"
    export_new = "return {download,cancel,remove,installed,getAsset,getPMTilesSource,storageEstimate,formatBytes,getCatalog};"
    if patched.count(export_old) != 1:
        raise ValueError("Expected exactly one data manager export block")
    return patched.replace(export_old, export_new, 1)


def patch_adapter(source: str) -> str:
    marker = 'const sourceKey = source.getKey();'
    if marker in source:
        if 'url: "pmtiles://" + sourceKey' not in source:
            raise ValueError("MapLibre PMTiles source patch is incomplete")
        return source
    old = '''    const file = new File([blob], region + ".pmtiles", { type: "application/vnd.pmtiles" });
    const localAssets = new URL("./assets/protomaps/", window.location.href).toString();
    const archive = new pmtiles.PMTiles(new pmtiles.FileSource(file));'''
    new = '''    const isByteSource = blob && typeof blob.getBytes === "function" && typeof blob.getKey === "function";
    const file = isByteSource ? null : new File([blob], region + ".pmtiles", { type: "application/vnd.pmtiles" });
    const source = isByteSource ? blob : new pmtiles.FileSource(file);
    const sourceKey = source.getKey();
    const localAssets = new URL("./assets/protomaps/", window.location.href).toString();
    const archive = new pmtiles.PMTiles(source);'''
    if source.count(old) != 1:
        raise ValueError("Expected exactly one MapLibre FileSource construction block")
    patched = source.replace(old, new, 1)
    old_url = 'sources: { offline: { type: "vector", url: "pmtiles://" + file.name,'
    new_url = 'sources: { offline: { type: "vector", url: "pmtiles://" + sourceKey,'
    if patched.count(old_url) != 1:
        raise ValueError("Expected exactly one PMTiles source URL block")
    return patched.replace(old_url, new_url, 1)


def patch_app(source: str) -> str:
    replacements = [
      ('const tileBlob=await NaviDataManager.getAsset(region,region);', 'const tileSource=await NaviDataManager.getPMTilesSource(region,region);'),
      ('if(tileBlob && NaviMapLibre.available()){', 'if(tileSource && NaviMapLibre.available()){'),
      ('const mapInfo=await NaviMapLibre.init(region,tileBlob);', 'const mapInfo=await NaviMapLibre.init(region,tileSource);'),
      ('const tileBlob = await NaviDataManager.getAsset(region, region);', 'const tileSource = await NaviDataManager.getPMTilesSource(region, region);'),
      ('if (!tileBlob) throw new Error("保存済みのオフライン地図が見つかりません");', 'if (!tileSource) throw new Error("保存済みのオフライン地図が見つかりません");'),
      ('mapInfo = await NaviMapLibre.init(region, tileBlob);', 'mapInfo = await NaviMapLibre.init(region, tileSource);'),
    ]
    patched = source
    for old,new in replacements:
      if old in patched:
        patched = patched.replace(old,new,1)
      elif new not in patched:
        raise ValueError("Expected app PMTiles source anchor: " + old)
    if "getPMTilesSource(region,region)" not in patched or "getPMTilesSource(region, region)" not in patched:
      raise ValueError("App PMTiles streaming source patch is incomplete")
    return patched


def patch_app_dir(app_dir: Path) -> bool:
    paths = {
      "manager": app_dir / "js" / "data-manager.js",
      "adapter": app_dir / "js" / "maplibre-adapter.js",
      "app": app_dir / "js" / "app.js",
    }
    if any(not p.is_file() for p in paths.values()):
      raise FileNotFoundError("Expected js/data-manager.js, js/maplibre-adapter.js, and js/app.js")
    old = {k:p.read_text(encoding="utf-8") for k,p in paths.items()}
    new = {"manager":patch_data_manager(old["manager"]),
           "adapter":patch_adapter(old["adapter"]),
           "app":patch_app(old["app"])}
    changed = any(new[k] != old[k] for k in old)
    for k,p in paths.items():
      if new[k] != old[k]: p.write_text(new[k],encoding="utf-8",newline="\n")
    return changed


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir",required=True,type=Path)
    args=parser.parse_args()
    changed=patch_app_dir(args.app_dir)
    print("PMTiles chunked IndexedDB streaming patch "+("applied" if changed else "already applied"))
    return 0

if __name__=="__main__":
    try: raise SystemExit(main())
    except Exception as exc:
      print(f"ERROR: {exc}",file=sys.stderr);raise SystemExit(1)
