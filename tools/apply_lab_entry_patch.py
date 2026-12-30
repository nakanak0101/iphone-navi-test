#!/usr/bin/env python3
"""Add a diagnostics-panel-only link to the manual decompression lab."""
from __future__ import annotations
import argparse, os, stat, tempfile
from pathlib import Path

ANCHOR='      <button id="copyGpsDiagnostics" type="button">診断をコピー</button>'
LINK='      <p class="note"><a id="openDecompressMemoryLab" href="./decompress-memory-lab.html">メモリ実験ページを開く</a>（手動調査専用）</p>'

def patch(source: str) -> str:
    if 'id="openDecompressMemoryLab"' in source:
        if source.count('id="openDecompressMemoryLab"') != 1:
            raise ValueError("duplicate decompression lab link")
        if source.count(ANCHOR) != 1:
            raise ValueError("GPS diagnostics copy button anchor is missing or duplicated")
        start=source.find('<details id="diagnosticsPanel">')
        end=source.find("</details>",start)
        pos=source.find('id="openDecompressMemoryLab"',start,end)
        anchor_pos=source.find(ANCHOR,start,end)
        if start<0 or end<0 or pos<0 or anchor_pos<0:
            raise ValueError("decompression link and copy button must remain inside diagnostics panel")
        return source
    if source.count(ANCHOR)!=1:
        raise ValueError("expected one exact GPS diagnostics copy button anchor")
    start=source.find('<details id="diagnosticsPanel">')
    end=source.find("</details>",start)
    anchor_pos=source.find(ANCHOR,start,end)
    if start<0 or end<0 or anchor_pos<0:
        raise ValueError("GPS diagnostics anchor is not inside diagnostics panel")
    return source.replace(ANCHOR,ANCHOR+"\n"+LINK,1)

def write_atomic(path: Path, content: str):
    mode=stat.S_IMODE(path.stat().st_mode)
    fd,tmp=tempfile.mkstemp(prefix=path.name+".",suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8",newline="") as f:f.write(content)
        os.chmod(tmp,mode);os.replace(tmp,path)
    except Exception:
        try:os.unlink(tmp)
        except OSError:pass
        raise

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir",required=True,type=Path)
    args=parser.parse_args()
    path=args.app_dir/"index.html"
    before=path.read_text(encoding="utf-8")
    after=patch(before)
    if after!=before:write_atomic(path,after)
    print("decompression diagnostics link "+("applied" if after!=before else "already applied"))

if __name__=="__main__":main()
