#!/usr/bin/env python3
"""Verify PMTiles integrity in bounded chunks in the existing regional downloader."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys


MARKER = "async function verifyPmtilesChunks(blob,file,signal,onProgress=()=>{}){"


def patch_source(source: str) -> str:
    if MARKER in source:
        required = (
            "function validateChunkIntegrityMetadata(file)",
            "await verifyPmtilesChunks(blob,file,signal,onProgress)",
            "!(isPmtiles && Array.isArray(file.sha256Chunks))",
            "PMTilesは4MiB単位のSHA-256検証に対応したカタログが必要です",
        )
        missing = [item for item in required if item not in source]
        if missing:
            raise ValueError("PMTiles chunk patch is partial: " + ", ".join(missing))
        return source

    old_validate_anchor = '''  function validatePackage(pkg, expectedRegion){
    if(!pkg||pkg.region!==expectedRegion||!pkg.version||!Array.isArray(pkg.files)||pkg.files.length===0)
      throw new Error("配信パッケージの形式が不正です");
    const keys=new Set();'''
    new_validate_anchor = '''  function validateChunkIntegrityMetadata(file){
    const hasChunkSize=file.sha256ChunkBytes!=null;
    const hasChunkHashes=file.sha256Chunks!=null;
    const isPmtiles=/\\.pmtiles$/i.test(file.name||"");
    if(hasChunkSize!==hasChunkHashes)throw new Error(file.name+" の分割SHA-256定義が不完全です");
    if(!hasChunkSize){
      if(isPmtiles&&file.sha256)throw new Error("PMTilesは4MiB単位のSHA-256検証に対応したカタログが必要です");
      return true;
    }
    if(!isPmtiles||!Number.isSafeInteger(file.sha256ChunkBytes)||
       file.sha256ChunkBytes<65536||file.sha256ChunkBytes>16777216||
       !Array.isArray(file.sha256Chunks)||file.sha256Chunks.length!==Math.ceil(file.bytes/file.sha256ChunkBytes)||
       file.sha256Chunks.length===0||file.sha256Chunks.some(hash=>typeof hash!=="string"||!/^[a-f0-9]{64}$/i.test(hash)))
      throw new Error(file.name+" の分割SHA-256定義が不正です");
    return true;
  }
  function validatePackage(pkg, expectedRegion){
    if(!pkg||pkg.region!==expectedRegion||!pkg.version||!Array.isArray(pkg.files)||pkg.files.length===0)
      throw new Error("配信パッケージの形式が不正です");
    const keys=new Set();'''
    if source.count(old_validate_anchor) != 1:
        raise ValueError("Could not locate unique validatePackage anchor")
    patched = source.replace(old_validate_anchor,new_validate_anchor,1)

    old_validate_loop = '''      keys.add(f.key);
      const u=new URL(f.url,location.href);'''
    new_validate_loop = '''      keys.add(f.key);
      validateChunkIntegrityMetadata(f);
      const u=new URL(f.url,location.href);'''
    if patched.count(old_validate_loop)!=1:
        raise ValueError("Could not locate unique package-file validation loop")
    patched=patched.replace(old_validate_loop,new_validate_loop,1)

    reader_anchor = '''  async function download(region,onProgress=()=>{}){'''
    helper = '''  async function verifyPmtilesChunks(blob,file,signal,onProgress=()=>{}){
    const chunkBytes=file.sha256ChunkBytes,expected=file.sha256Chunks;
    if(!blob||!Number.isSafeInteger(blob.size)||blob.size!==file.bytes)
      throw new Error(file.name+" の分割検証サイズが一致しません");
    validateChunkIntegrityMetadata(file);
    if(!Array.isArray(expected)||!expected.length)
      throw new Error(file.name+" の分割SHA-256情報がありません");
    if(typeof crypto==="undefined"||!crypto.subtle)
      throw new Error("分割SHA-256検証に必要なWeb Crypto APIが利用できません");
    let verified=0;
    for(let index=0;index<expected.length;index++){
      throwIfAborted(signal);
      const start=index*chunkBytes,end=Math.min(blob.size,start+chunkBytes);
      const part=blob.slice(start,end);
      const buffer=await part.arrayBuffer();
      throwIfAborted(signal);
      if(buffer.byteLength!==end-start)throw new Error(file.name+" の分割データ長が一致しません ("+(index+1)+")");
      const digest=await crypto.subtle.digest("SHA-256",buffer);
      throwIfAborted(signal);
      const actual=[...new Uint8Array(digest)].map(b=>b.toString(16).padStart(2,"0")).join("");
      if(actual.toLowerCase()!==expected[index].toLowerCase())
        throw new Error(file.name+" の分割SHA-256検証に失敗 ("+(index+1)+"/"+expected.length+")");
      verified++;
      onProgress({phase:"integrity",file:file.name,verifiedChunks:verified,totalChunks:expected.length});
    }
    if(verified!==expected.length)throw new Error(file.name+" の分割SHA-256検証が完了していません");
    return {verifiedChunks:verified,totalChunks:expected.length,chunkBytes,bytes:blob.size};
  }

'''
    if patched.count(reader_anchor)!=1:
        raise ValueError("Could not locate unique download function anchor")
    patched=patched.replace(reader_anchor,helper+reader_anchor,1)

    old_sha = '''        // SHA-256 is applied to compressed JSON indexes; large PMTiles are size-checked
        // and then parsed by the PMTiles reader to avoid a second huge ArrayBuffer allocation.
        if(file.sha256){
          if(typeof crypto === "undefined" || !crypto.subtle)
            throw new Error("SHA-256検証に必要なWeb Crypto APIが利用できません");
          const digest=await crypto.subtle.digest("SHA-256",await blob.arrayBuffer());
          throwIfAborted(signal);
          const hash=[...new Uint8Array(digest)].map(b=>b.toString(16).padStart(2,"0")).join("");
          if(hash.toLowerCase()!==file.sha256.toLowerCase())throw new Error(file.name+" のSHA-256検証に失敗");
        }'''
    new_sha = '''        const isPmtiles=/\\.pmtiles$/i.test(file.name||"");
        if(isPmtiles&&Array.isArray(file.sha256Chunks)){
          // Verify each bounded Blob slice. Never create a second ArrayBuffer the size of the full PMTiles archive.
          await verifyPmtilesChunks(blob,file,signal,onProgress);
          throwIfAborted(signal);
        }
        // Non-PMTiles assets retain the existing whole-file digest behavior.
        // Legacy PMTiles without hashes remain header-checked for catalog compatibility.
        if(file.sha256&&!(isPmtiles&&Array.isArray(file.sha256Chunks))){
          if(typeof crypto === "undefined" || !crypto.subtle)
            throw new Error("SHA-256検証に必要なWeb Crypto APIが利用できません");
          const digest=await crypto.subtle.digest("SHA-256",await blob.arrayBuffer());
          throwIfAborted(signal);
          const hash=[...new Uint8Array(digest)].map(b=>b.toString(16).padStart(2,"0")).join("");
          if(hash.toLowerCase()!==file.sha256.toLowerCase())throw new Error(file.name+" のSHA-256検証に失敗");
        }'''
    if patched.count(old_sha)!=1:
        raise ValueError("Could not locate unique existing full-file SHA-256 block")
    patched=patched.replace(old_sha,new_sha,1)

    return patched


def patch_app_dir(app_dir: Path) -> bool:
    path=app_dir/"js"/"data-manager.js"
    if not path.is_file():
        raise FileNotFoundError("Expected js/data-manager.js in the application archive")
    old=path.read_text(encoding="utf-8")
    new=patch_source(old)
    if new!=old:
        path.write_text(new,encoding="utf-8",newline="\\n")
    return new!=old


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir",required=True,type=Path)
    args=parser.parse_args()
    changed=patch_app_dir(args.app_dir.resolve())
    print("PMTiles chunk integrity patch "+("applied" if changed else "already applied"))
    return 0


if __name__=="__main__":
    try: raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}",file=sys.stderr)
        raise SystemExit(1)
