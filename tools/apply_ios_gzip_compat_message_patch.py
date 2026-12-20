#!/usr/bin/env python3
"""Clarify the minimum iOS version when gzip DecompressionStream is unavailable."""
from __future__ import annotations
import argparse, os, stat, tempfile
from pathlib import Path

OLD='throw new Error("このSafariはgzip展開に対応していません")'
NEW='throw new Error("このSafariはgzip展開に対応していません。iOS 16.4以降のSafariが必要です")'

def patch(app_dir:Path)->None:
    target=app_dir/"js/app.js"
    source=target.read_text(encoding="utf-8")
    old_count,new_count=source.count(OLD),source.count(NEW)
    if old_count==1 and new_count==0:
        updated=source.replace(OLD,NEW,1)
        mode=stat.S_IMODE(target.stat().st_mode)
        fd,tmp=tempfile.mkstemp(prefix=target.name+".",dir=target.parent)
        try:
            os.fchmod(fd,mode)
            with os.fdopen(fd,"w",encoding="utf-8",newline="") as stream:stream.write(updated)
            os.replace(tmp,target)
        except Exception:
            try:os.unlink(tmp)
            except OSError:pass
            raise
        print("iOS 16.4+ gzip compatibility message applied")
    elif old_count==0 and new_count==1:
        print("iOS gzip compatibility message already applied")
    else:
        raise SystemExit(f"Unexpected gzip fallback message (old={old_count}, new={new_count})")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--app-dir",type=Path,required=True)
    patch(parser.parse_args().app_dir.resolve())
