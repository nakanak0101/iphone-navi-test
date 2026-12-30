#!/usr/bin/env python3
"""Wrap long diagnostics safely on narrow iPhone screens and add section headings."""
from __future__ import annotations
import argparse, os, stat, tempfile
from pathlib import Path

CSS_MARKER = "/* DIAGNOSTICS SAFE WRAP: 2026-12-30 */"
CSS_BLOCK = r"""

/* DIAGNOSTICS SAFE WRAP: 2026-12-30 */
#diagnosticsOutput,
#gpsDiagnosticsOutput {
  display: block;
  box-sizing: border-box;
  width: 100%;
  max-width: 100%;
  min-width: 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  word-break: break-word;
  font-size: 12px;
  line-height: 1.5;
}
#diagnosticsPanel {
  min-width: 0;
  max-width: 100%;
}
#diagnosticsPanel pre {
  overflow-x: hidden;
  overflow-y: auto;
  max-width: 100%;
}
"""

def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source: return source
    count=source.count(old)
    if count!=1: raise ValueError(f"{label}: expected one exact anchor, found {count}")
    return source.replace(old,new,1)

def patch_css(source: str) -> str:
    if CSS_MARKER in source:
        required=("white-space: pre-wrap","overflow-wrap: anywhere","max-width: 100%","font-size: 12px")
        missing=[x for x in required if x not in source]
        if missing: raise ValueError("diagnostics wrapping CSS is incomplete: "+", ".join(missing))
        return source
    return source.rstrip()+"\n"+CSS_BLOCK.lstrip()

def patch_stage(source: str) -> str:
    if '"【GPS】"' in source and '"【地図】"' in source and '"【ビルド】"' in source:
        required=('"【保存】 保存状態は設定画面で確認できます",','"【起動】",')
        missing=[x for x in required if x not in source]
        if missing: raise ValueError("diagnostics section headings are incomplete: "+", ".join(missing))
        return source
    source=replace_once(
        source,
        '"iPhone NAVI 診断（個人情報なし）",\n      "GPS取得: "',
        '"iPhone NAVI 診断（個人情報なし）",\n      "【GPS】",\n      "GPS取得: "',
        "GPS section heading")
    source=replace_once(
        source,
        '"マーカー描画: "',
        '"【地図】",\n      "マーカー描画: "',
        "map section heading")
    source=replace_once(
        source,
        '"Build: runtime="',
        '"【ビルド】",\n      "Build: runtime="',
        "build section heading")
    source=replace_once(
        source,
        '"Boot: phase="',
        '"【保存】 保存状態は設定画面で確認できます",\n      "【起動】",\n      "Boot: phase="',
        "storage and boot section headings")
    return source

def write_atomic(path: Path, content: str) -> None:
    mode=stat.S_IMODE(path.stat().st_mode)
    fd,tmp=tempfile.mkstemp(prefix=path.name+".",suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8",newline="") as f:f.write(content)
        os.chmod(tmp,mode);os.replace(tmp,path)
    except Exception:
        try:os.unlink(tmp)
        except OSError:pass
        raise

def patch_dir(root: Path) -> bool:
    targets={"css/navi.css":patch_css,"js/stage-diagnostics.js":patch_stage}
    changes=[]
    for rel,fn in targets.items():
        path=root/rel
        if not path.is_file():raise FileNotFoundError(str(path))
        before=path.read_text(encoding="utf-8")
        after=fn(before)
        changes.append((path,before,after))
    for path,before,after in changes:
        if before!=after:write_atomic(path,after)
    return any(before!=after for _,before,after in changes)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir",required=True,type=Path)
    args=parser.parse_args()
    print("Diagnostics wrap patch "+("applied" if patch_dir(args.app_dir) else "already applied"))

if __name__=="__main__":main()
