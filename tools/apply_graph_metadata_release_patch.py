#!/usr/bin/env python3
"""Guard metadata reads after the raw routing payload has been released."""
from __future__ import annotations
import argparse, os, stat, tempfile
from pathlib import Path

REPLACEMENTS=(
 ("const restrictions=Number(raw.metadata?.restrictionRelationsFound||0);","const restrictions=Number(graph.metadata?.restrictionRelationsFound||0);"),
 ("const compiled=Number(raw.metadata?.turnRestrictionsCompiled||raw.turnRestrictions?.length||0);","const compiled=Number(graph.metadata?.turnRestrictionsCompiled||graph.turnRestrictions?.length||0);"),
 ("const unsupported=Number(raw.metadata?.turnRestrictionsUnsupported||0);","const unsupported=Number(graph.metadata?.turnRestrictionsUnsupported||0);"),
 ("const outside=Number(raw.metadata?.turnRestrictionsOutsideGraph||0);","const outside=Number(graph.metadata?.turnRestrictionsOutsideGraph||0);"),
)

def write_atomic(path:Path,content:str)->None:
 mode=stat.S_IMODE(path.stat().st_mode);fd,tmp=tempfile.mkstemp(prefix=path.name+".",dir=path.parent)
 try:
  os.fchmod(fd,mode)
  with os.fdopen(fd,"w",encoding="utf-8",newline="") as f:f.write(content)
  os.replace(tmp,path)
 except Exception:
  try:os.unlink(tmp)
  except OSError:pass
  raise

def patch(app_dir:Path)->None:
 target=app_dir/"js/app.js";source=target.read_text(encoding="utf-8")
 start=source.find("async function loadOfflineRegion(")
 end=source.find("async function loadOfflineMapOnly(",start+1)
 if start<0 or end<0:raise SystemExit("Could not locate loadOfflineRegion block")
 block=source[start:end];updated=block;changed=0
 for old,new in REPLACEMENTS:
  a,b=updated.count(old),updated.count(new)
  if a==1 and b==0:updated=updated.replace(old,new,1);changed+=1
  elif a==0 and b==1:continue
  else:raise SystemExit(f"Unexpected metadata read shape (old={a}, new={b})")
 if changed:write_atomic(target,source[:start]+updated+source[end:])
 print("Graph metadata reads use converted graph" if changed else "Graph metadata reads already use converted graph")

if __name__=="__main__":
 parser=argparse.ArgumentParser();parser.add_argument("--app-dir",type=Path,required=True)
 patch(parser.parse_args().app_dir.resolve())
