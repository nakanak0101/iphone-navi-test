#!/usr/bin/env python3
"""Add opt-in phase timing and optional JS-heap snapshots to routing startup."""
from __future__ import annotations
import argparse
from pathlib import Path

MARKER = 'const NAVI_MEMORY_DIAG_PARAM = "naviMemoryDiagnostics";'

def patch_app(source: str) -> str:
    if MARKER in source:
        required=(
            'new URL(location.href).searchParams.get(NAVI_MEMORY_DIAG_PARAM)==="1"',
            'function naviMemoryDiagReport(stage,started,details={})',
            'gzip-decode+utf8-text',
            'json-parse',
            'graph-conversion',
            'raw-reference-released',
            'NaviOSMGraph.toGraph(raw,{consume:true})',
        )
        missing=[item for item in required if item not in source]
        if missing: raise ValueError("partial graph phase diagnostics patch: "+", ".join(missing))
        return source

    anchor='  const $=id=>document.getElementById(id);\n'
    diagnostics='''  const NAVI_MEMORY_DIAG_PARAM = "naviMemoryDiagnostics";
  const NAVI_MEMORY_DIAG_ENABLED = (() => {
    try { return new URL(location.href).searchParams.get(NAVI_MEMORY_DIAG_PARAM)==="1"; }
    catch (_) { return false; }
  })();
  const naviMemoryDiagNow = () =>
    typeof globalThis.performance!=="undefined" && globalThis.performance.now
      ? globalThis.performance.now() : Date.now();
  const naviMemoryDiagHeap = () => {
    const m=globalThis.performance?.memory;
    if(!m || !Number.isFinite(m.usedJSHeapSize))return null;
    return {usedJSHeapBytes:m.usedJSHeapSize,totalJSHeapBytes:Number.isFinite(m.totalJSHeapSize)?m.totalJSHeapSize:null,
      jsHeapLimitBytes:Number.isFinite(m.jsHeapSizeLimit)?m.jsHeapSizeLimit:null};
  };
  function naviMemoryDiagReport(stage,started,details={}){
    if(!NAVI_MEMORY_DIAG_ENABLED)return;
    try{
      console.info("[NaviMemoryPhase]",{stage,elapsedMs:Math.max(0,naviMemoryDiagNow()-started),
        ...details,jsHeap:naviMemoryDiagHeap()});
    }catch(_){}
  }
'''
    if source.count(anchor)!=1: raise ValueError("unique app entry anchor not found")
    source=source.replace(anchor,anchor+diagnostics,1)

    old='''    let raw=JSON.parse(await decodePackageJSON(blob));
    graph=NaviOSMGraph.toGraph(raw,{consume:true});
    raw=null;'''
    new='''    const routingBlobBytes=blob.size;
    const decodeStarted=naviMemoryDiagNow(),decodeHeapBefore=naviMemoryDiagHeap();
    let routingText=await decodePackageJSON(blob);
    const routingTextChars=routingText.length;
    naviMemoryDiagReport("gzip-decode+utf8-text",decodeStarted,{
      compressedBlobBytes:routingBlobBytes,decodedTextChars:routingTextChars,heapBefore:decodeHeapBefore
    });
    const parseStarted=naviMemoryDiagNow(),parseHeapBefore=naviMemoryDiagHeap();
    let raw=JSON.parse(routingText);
    routingText=null;
    naviMemoryDiagReport("json-parse+text-release",parseStarted,{
      decodedTextChars:routingTextChars,heapBefore:parseHeapBefore
    });
    const graphStarted=naviMemoryDiagNow(),graphHeapBefore=naviMemoryDiagHeap();
    graph=NaviOSMGraph.toGraph(raw,{consume:true});
    naviMemoryDiagReport("graph-conversion",graphStarted,{heapBefore:graphHeapBefore});
    raw=null;
    naviMemoryDiagReport("raw-reference-released",naviMemoryDiagNow(),{note:"Reference cleared; no forced GC or process-memory claim"});'''
    if source.count(old)!=1: raise ValueError("expected consuming routing startup block exactly once")
    return source.replace(old,new,1)

def patch_app_dir(app_dir: Path) -> bool:
    path=app_dir/"js"/"app.js"
    if not path.is_file(): raise FileNotFoundError("js/app.js not found")
    old=path.read_text(encoding="utf-8")
    new=patch_app(old)
    if new!=old:path.write_text(new,encoding="utf-8",newline="\n")
    return new!=old

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--app-dir",type=Path,required=True)
    changed=patch_app_dir(p.parse_args().app_dir)
    print("Graph phase diagnostics patch "+("applied" if changed else "already applied"))

if __name__=="__main__":main()
