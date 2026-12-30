#!/usr/bin/env python3
"""Move GPS permission diagnostics startup after state initialization and catch rejection."""
from __future__ import annotations
import argparse, os, re, stat, tempfile
from pathlib import Path

CALL = "  refreshGpsPermissionDiagnostic();"
OLD_AFTER = "  let gpsWatchdogTimer = null;"
NEW_AFTER = """  let gpsWatchdogTimer = null;

  // Start permission diagnostics only after every GPS state binding is initialized.
  refreshGpsPermissionDiagnostic().catch(() => {
    gpsPermissionApiState = "unknown";
    gpsDiagnosticState.permission = "prompt";
    publishGpsProbeState();
  });"""

def patch_app(source: str) -> str:
    if "refreshGpsPermissionDiagnostic().catch(() =>" in source:
        if source.count("refreshGpsPermissionDiagnostic().catch(() =>") != 1:
            raise ValueError("duplicate caught GPS permission startup call")
        if source.splitlines().count(CALL) != 0:
            raise ValueError("uncaught GPS permission startup call remains")
        marker=source.find(NEW_AFTER)
        if marker < 0:
            raise ValueError("caught call exists but was not moved after state initialization")
        declarations=source.find("let gpsPermissionApiState")
        if declarations < 0 or declarations > marker:
            raise ValueError("GPS permission state is declared after startup call")
        return source
    if source.splitlines().count(CALL) != 1:
        raise ValueError("expected exactly one startup refreshGpsPermissionDiagnostic() call")
    if source.count(OLD_AFTER) != 1:
        raise ValueError("expected exactly one gpsWatchdogTimer declaration")
    source=source.replace(CALL+"\n\n","",1)
    source=source.replace(OLD_AFTER,NEW_AFTER,1)
    call_index=source.index("refreshGpsPermissionDiagnostic().catch(() =>")
    for name in ("gpsPermissionApiState","gpsPermissionObject","gpsPermissionChangeHandler",
                 "userWantsGps","gpsState"):
        declaration=source.find("let "+name)
        if declaration < 0 or declaration > call_index:
            raise ValueError(name+" is not initialized before permission diagnostics startup")
    if not re.search(r"\\bwatching\\s*=\\s*false", source[:call_index]):
        raise ValueError("watching is not initialized before permission diagnostics startup")
    return source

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
    path=args.app_dir/"js/app.js"
    before=path.read_text(encoding="utf-8")
    after=patch_app(before)
    if after!=before:write_atomic(path,after)
    print("GPS startup init-order patch "+("applied" if after!=before else "already applied"))

if __name__=="__main__":main()
