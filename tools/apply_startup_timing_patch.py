#!/usr/bin/env python3
"""Add low-overhead startup timing diagnostics to the V1.6.1 app."""
from __future__ import annotations
import argparse
from pathlib import Path

HELPER = """  async function measureStartupStage(stage, inputSize, inputUnit, operation) {
    const startedAt = performance.now();
    const heapBefore = performance.memory?.usedJSHeapSize;
    try {
      const result = await operation();
      const record = { stage, durationMs: Math.round((performance.now() - startedAt) * 10) / 10 };
      if (Number.isFinite(inputSize)) { record.inputSize = inputSize; record.inputUnit = inputUnit; }
      // These are JS heap snapshots, never WebKit process-RSS or peak-memory measurements.
      const heapAfter = performance.memory?.usedJSHeapSize;
      if (Number.isFinite(heapBefore)) record.jsHeapBeforeBytes = heapBefore;
      if (Number.isFinite(heapAfter)) record.jsHeapAfterBytes = heapAfter;
      if (Number.isFinite(heapBefore) && Number.isFinite(heapAfter))
        record.jsHeapDeltaBytes = heapAfter - heapBefore;
      console.info("[NAVI_STARTUP]", record);
      return result;
    } catch (error) {
      console.warn("[NAVI_STARTUP]", { stage, failed: true,
        durationMs: Math.round((performance.now() - startedAt) * 10) / 10,
        message: String(error?.message || error) });
      throw error;
    }
  }
"""

REPLACEMENTS = [
('''    const blob=await NaviDataManager.getAsset(region,region+"-routing");
    if(!blob)throw new Error("道路データが保存されていません");
    let raw=JSON.parse(await decodePackageJSON(blob));
    graph=NaviOSMGraph.toGraph(raw,{consume:true});
    raw=null;''', '''    const startupStartedAt=performance.now();
    const blob=await measureStartupStage("routing-blob-read", null, null,
      ()=>NaviDataManager.getAsset(region,region+"-routing"));
    if(!blob)throw new Error("道路データが保存されていません");
    let routingText=await measureStartupStage("routing-decompress", blob.size, "compressed-bytes",
      ()=>decodePackageJSON(blob));
    let raw=await measureStartupStage("routing-json-parse", routingText.length, "UTF-16-code-units",
      ()=>JSON.parse(routingText));
    routingText=null;
    graph=await measureStartupStage("routing-graph-convert", null, null,
      ()=>NaviOSMGraph.toGraph(raw,{consume:true}));
    raw=null;'''),
('''    const poiBlob=await NaviDataManager.getAsset(region,region+"-poi");
    activePois=poiBlob?JSON.parse(await decodePackageJSON(poiBlob)):[];
    const addressBlob=await NaviDataManager.getAsset(region,region+"-addresses");
    activeAddresses=addressBlob?JSON.parse(await decodePackageJSON(addressBlob)):[];''', '''    const poiBlob=await measureStartupStage("poi-blob-read", null, null,
      ()=>NaviDataManager.getAsset(region,region+"-poi"));
    if(poiBlob){
      let poiText=await measureStartupStage("poi-decompress", poiBlob.size, "compressed-bytes",
        ()=>decodePackageJSON(poiBlob));
      activePois=await measureStartupStage("poi-json-parse", poiText.length, "UTF-16-code-units",
        ()=>JSON.parse(poiText));
      poiText=null;
    }else activePois=[];
    const addressBlob=await measureStartupStage("address-blob-read", null, null,
      ()=>NaviDataManager.getAsset(region,region+"-addresses"));
    if(addressBlob){
      let addressText=await measureStartupStage("address-decompress", addressBlob.size, "compressed-bytes",
        ()=>decodePackageJSON(addressBlob));
      activeAddresses=await measureStartupStage("address-json-parse", addressText.length, "UTF-16-code-units",
        ()=>JSON.parse(addressText));
      addressText=null;
    }else activeAddresses=[];'''),
('''    const tileBlob=await NaviDataManager.getAsset(region,region);
    $("mapLibre").hidden=true;$("mapCanvas").style.visibility="visible";''', '''    const tileBlob=await measureStartupStage("pmtiles-blob-read", null, null,
      ()=>NaviDataManager.getAsset(region,region));
    $("mapLibre").hidden=true;$("mapCanvas").style.visibility="visible";'''),
('''        const mapInfo=await NaviMapLibre.init(region,tileBlob);''', '''        const mapInfo=await measureStartupStage("pmtiles-map-init", tileBlob.size, "pmtiles-bytes",
          ()=>NaviMapLibre.init(region,tileBlob));'''),
('''    return graph;
  }
  async function decodePackageJSON(blob){''', '''    console.info("[NAVI_STARTUP]", { stage: "navigation-ready",
      totalDurationMs: Math.round((performance.now() - startupStartedAt) * 10) / 10,
      region: graph.region || region,
      poiCount: activePois.length, addressCount: activeAddresses.length });
    return graph;
  }
  async function decodePackageJSON(blob){''')
]

def apply(app_dir: Path) -> bool:
    path = app_dir / "js" / "app.js"
    if not path.is_file():
        raise FileNotFoundError(f"missing app source: {path}")
    source = path.read_text(encoding="utf-8")
    if 'console.info("[NAVI_STARTUP]"' in source:
        required = ('routing-blob-read', 'routing-decompress', 'routing-json-parse',
                    'routing-graph-convert', 'poi-json-parse', 'address-json-parse',
                    'pmtiles-map-init', 'navigation-ready')
        if all(marker in source for marker in required):
            return False
        raise ValueError("partial startup timing instrumentation detected")
    anchor = '  const $=id=>document.getElementById(id);\n'
    if source.count(anchor) != 1:
        raise ValueError("app.js startup insertion anchor missing or ambiguous")
    updated = source.replace(anchor, anchor + HELPER, 1)
    for old, new in REPLACEMENTS:
        if updated.count(old) != 1:
            raise ValueError(f"startup patch anchor missing or ambiguous: {old[:72]!r}")
        updated = updated.replace(old, new, 1)
    path.write_text(updated, encoding="utf-8")
    return True

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", required=True, type=Path)
    args = parser.parse_args()
    changed = apply(args.app_dir)
    print("startup timing patch: " + ("applied" if changed else "already applied"))

if __name__ == "__main__":
    main()
