#!/usr/bin/env python3
"""Patch the offline downloader to verify PMTiles in bounded chunks."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys


HELPER = """  async function verifyPMTilesChunks(blob, file, signal, onProgress = () => {}) {
    const chunkBytes = file.sha256ChunkBytes;
    const hashes = file.sha256Chunks;
    if (!Number.isSafeInteger(chunkBytes) || chunkBytes < 65536 || chunkBytes > 16777216 || !Array.isArray(hashes))
      throw new Error(file.name + " の分割SHA-256情報が不正です");
    if (blob.size !== file.bytes) throw new Error(file.name + " のサイズ検証に失敗");
    const expectedCount = Math.ceil(file.bytes / chunkBytes);
    if (hashes.length !== expectedCount || hashes.some(hash => typeof hash !== "string" || !/^[a-f0-9]{64}$/i.test(hash)))
      throw new Error(file.name + " の分割SHA-256一覧が不正です");
    if (typeof crypto === "undefined" || !crypto.subtle)
      throw new Error("SHA-256検証に必要なWeb Crypto APIが利用できません");

    for (let index = 0; index < hashes.length; index++) {
      throwIfAborted(signal);
      const start = index * chunkBytes;
      const end = Math.min(file.bytes, start + chunkBytes);
      const chunkBuffer = await blob.slice(start, end).arrayBuffer();
      const digest = await crypto.subtle.digest("SHA-256", chunkBuffer);
      throwIfAborted(signal);
      const actual = [...new Uint8Array(digest)].map(byte => byte.toString(16).padStart(2, "0")).join("");
      if (actual.toLowerCase() !== hashes[index].toLowerCase())
        throw new Error(file.name + " の分割SHA-256検証に失敗 (chunk " + index + ")");
      onProgress({ phase: "integrity", file: file.name, verifiedChunks: index + 1, totalChunks: hashes.length });
    }
    return true;
  }

  if (window.__NAVI_TEST__ === true) window.__NAVI_PM_CHUNK_VERIFY__ = verifyPMTilesChunks;
"""


def patch_data_manager(source: str) -> str:
    marker = "async function verifyPMTilesChunks(blob, file, signal, onProgress = () => {})"
    if marker in source:
        required = (
            "blob.slice(start, end).arrayBuffer()",
            "file.sha256ChunkBytes",
            "chunkBytes < 65536",\n            "chunkBytes > 16777216",
            "file.sha256Chunks",
            "window.__NAVI_PM_CHUNK_VERIFY__ = verifyPMTilesChunks",
            "const isPMTiles = file.name?.toLowerCase().endsWith(\".pmtiles\") === true;",
            "await verifyPMTilesChunks(blob, file, signal, onProgress);",
            "else if (file.sha256)",
        )
        missing = [item for item in required if item not in source]
        if missing:
            raise ValueError("PMTiles chunk verifier patch is incomplete: " + ", ".join(missing))
        return source

    validate_anchor = "      keys.add(f.key);"
    validate_new = """      keys.add(f.key);
      const hasChunkBytes = f.sha256ChunkBytes != null;
      const hasChunkHashes = f.sha256Chunks != null;
      if (hasChunkBytes !== hasChunkHashes)
        throw new Error("分割SHA-256情報が不完全です");
      if (hasChunkBytes) {
        if (!f.name.toLowerCase().endsWith(".pmtiles") ||
            !Number.isSafeInteger(f.sha256ChunkBytes) || f.sha256ChunkBytes < 65536 || f.sha256ChunkBytes > 16777216 ||
            !Array.isArray(f.sha256Chunks) ||
            f.sha256Chunks.length !== Math.ceil(f.bytes / f.sha256ChunkBytes) ||
            f.sha256Chunks.some(hash => typeof hash !== "string" || !/^[a-f0-9]{64}$/i.test(hash)))
          throw new Error("PMTiles分割SHA-256情報が不正です");
      }"""
    if source.count(validate_anchor) != 1:
        raise ValueError("Expected exactly one package file validation anchor")
    patched = source.replace(validate_anchor, validate_new, 1)

    put_anchor = "  async function putAsset(key,blob,meta){"
    if patched.count(put_anchor) != 1:
        raise ValueError("Expected exactly one putAsset helper anchor")
    patched = patched.replace(put_anchor, HELPER + "\n" + put_anchor, 1)

    old_block = """        // SHA-256 is applied to compressed JSON indexes; large PMTiles are size-checked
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
        if(file.name?.toLowerCase().endsWith(".pmtiles")){"""
    new_block = """        const isPMTiles = file.name?.toLowerCase().endsWith(".pmtiles") === true;
        if (isPMTiles) {
          if (Array.isArray(file.sha256Chunks)) {
            await verifyPMTilesChunks(blob, file, signal, onProgress);
          } else if (file.sha256) {
            throw new Error("PMTiles分割SHA-256情報がありません。最新の地域パッケージを使用してください");
          }
        } else if (file.sha256) {
          if(typeof crypto === "undefined" || !crypto.subtle)
            throw new Error("SHA-256検証に必要なWeb Crypto APIが利用できません");
          const digest=await crypto.subtle.digest("SHA-256",await blob.arrayBuffer());
          throwIfAborted(signal);
          const hash=[...new Uint8Array(digest)].map(b=>b.toString(16).padStart(2,"0")).join("");
          if(hash.toLowerCase()!==file.sha256.toLowerCase())throw new Error(file.name+" のSHA-256検証に失敗");
        }
        // Validate the PMTiles header while the device is still online. This
        // reads only archive metadata through FileSource, not the full tile data.
        if(isPMTiles){"""
    if patched.count(old_block) != 1:
        raise ValueError("Expected exactly one PMTiles download integrity block")
    patched = patched.replace(old_block, new_block, 1)
    return patched


def patch_app_dir(app_dir: Path) -> bool:
    path = app_dir / "js" / "data-manager.js"
    if not path.is_file():
        raise FileNotFoundError("Expected js/data-manager.js")
    original = path.read_text(encoding="utf-8")
    updated = patch_data_manager(original)
    if updated != original:
        path.write_text(updated, encoding="utf-8")
    return updated != original


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    args = parser.parse_args()
    changed = patch_app_dir(args.app_dir)
    print("PMTiles chunk verification patch " + ("applied" if changed else "already applied"))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
