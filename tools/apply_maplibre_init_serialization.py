#!/usr/bin/env python3
"""Serialize MapLibre initialization and coalesce identical in-flight requests."""
from __future__ import annotations
import argparse
import os
import stat
import tempfile
from pathlib import Path

OLD_STATE = "  let map = null, protocol = null, ready = false;"
NEW_STATE = """  let map = null, protocol = null, ready = false;
  let initPromise = null, initKey = null;
  let activeInitKey = null, activeInitResult = null;"""

NEW_INIT = r'''  async function performMapInit(region, source, requestKey) {
    if (map) { map.remove(); map = null; }
    ready = false;
    activeInitKey = null;
    activeInitResult = null;
    userInteractedWithMap = false;
    state.buildingsAvailable = false;
    lastGpsPosition = null;
    lastGpsSetAt = null;
    lastMarkerOnScreen = null;
    lastMarkerRendered = null;
    pendingGpsIdleHandler = null;

    const localAssets = new URL("./assets/protomaps/", window.location.href).toString();
    const archive = new pmtiles.PMTiles(source);
    if (!protocol) {
      protocol = new pmtiles.Protocol();
      maplibregl.addProtocol("pmtiles", protocol.tile);
    }
    protocol.add(archive);

    let candidateMap = null;
    try {
      const header = await archive.getHeader();
      candidateMap = new maplibregl.Map({
        container: "mapLibre",
        center: [header.centerLon || 140.1, header.centerLat || 35.6],
        zoom: header.maxZoom ? Math.min(12, header.maxZoom - 1) : 9,
        pitch: 0,
        bearing: 0,
        maxPitch: 72,
        attributionControl: true,
        style: {
          version: 8,
          glyphs: localAssets + "fonts/{fontstack}/{range}.pbf",
          sprite: localAssets + "sprites/current/dark",
          sources: { offline: { type: "vector", url: "pmtiles://" + source.getKey(),
            attribution: "© OpenStreetMap contributors · Protomaps" } },
          layers: basemaps.layers("offline", basemaps.namedFlavor("dark"), { lang: "ja" })
        }
      });
      map = candidateMap;
      if (typeof candidateMap.on === "function") {
        const markUserMapInteraction = event => {
          if (event && event.originalEvent) userInteractedWithMap = true;
        };
        for (const eventName of ["dragstart", "zoomstart", "rotatestart", "pitchstart"]) {
          candidateMap.on(eventName, markUserMapInteraction);
        }
      }
      candidateMap.addControl(new maplibregl.NavigationControl({ visualizePitch: true, showCompass: true }), "bottom-right");
      await new Promise((resolve, reject) => {
        candidateMap.once("load", resolve);
        candidateMap.once("error", event => reject(event.error || event));
      });

      // Only the current candidate map can publish ready state.
      if (map !== candidateMap) throw new Error("MapLibre initialization was superseded");
      ready = true;
      state.buildingsAvailable = installBuildingExtrusion();
      applyCamera(0);
      const result = { header, buildingsAvailable: state.buildingsAvailable };
      activeInitKey = requestKey;
      activeInitResult = result;
      return result;
    } catch (error) {
      if (map === candidateMap && candidateMap) {
        try { candidateMap.remove(); } catch (_) {}
        map = null;
      }
      ready = false;
      activeInitKey = null;
      activeInitResult = null;
      throw error;
    }
  }

  async function init(region, blob) {
    if (!available()) throw new Error("MapLibre / PMTilesライブラリがまだ読み込まれていません");
    if (!blob) throw new Error("PMTilesデータが保存されていません");

    const isByteSource = typeof blob.getBytes === "function" && typeof blob.getKey === "function";
    const file = isByteSource ? null : new File([blob], region + ".pmtiles", { type: "application/vnd.pmtiles" });
    const source = isByteSource ? blob : new pmtiles.FileSource(file);
    const sourceKey = source.getKey();
    const requestKey = String(region) + "|" + String(sourceKey);

    if (ready && map && activeInitKey === requestKey) return activeInitResult;

    // Identical concurrent requests share one initialization. A different
    // region/source waits for the current map to settle before replacing it.
    if (initPromise) {
      if (initKey === requestKey) return initPromise;
      try { await initPromise; } catch (_) {}
      return init(region, blob);
    }

    const pending = performMapInit(region, source, requestKey);
    initPromise = pending;
    initKey = requestKey;
    try {
      return await pending;
    } finally {
      if (initPromise === pending) {
        initPromise = null;
        initKey = null;
      }
    }
  }
'''

def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count=source.count(old)
    if count!=1:
        raise ValueError(f"{label}: expected one exact anchor, found {count}")
    return source.replace(old,new,1)

def patch_adapter(source: str) -> str:
    if "let initPromise = null, initKey = null;" in source and "async function performMapInit(region, source, requestKey)" not in source:
        raise ValueError("partial MapLibre init serialization found; refusing to stack another patch")
    if "async function performMapInit(region, source, requestKey)" in source:
        required=("let initPromise = null, initKey = null;",
                  "if (initKey === requestKey) return initPromise;",
                  "if (ready && map && activeInitKey === requestKey) return activeInitResult;",
                  "Only the current candidate map can publish ready state.")
        missing=[item for item in required if item not in source]
        if missing: raise ValueError("existing MapLibre init serialization is incomplete: "+", ".join(missing))
        return source
    source=replace_once(source,OLD_STATE,NEW_STATE,"init state variables")
    start=source.find("  async function init(region, blob) {")
    end=source.find("\n  function setRoute(graph, result) {",start)
    if start<0 or end<0 or end<=start:
        raise ValueError("MapLibre init function boundaries not found")
    source=source[:start]+NEW_INIT+source[end:]
    for token in (
        "async function performMapInit(region, source, requestKey)",
        "activeInitKey = requestKey",
        "if (initKey === requestKey) return initPromise;",
        "await initPromise",
        "candidateMap.once(\"load\"",
        "candidateMap.once(\"error\"",
    ):
        if token not in source: raise ValueError("MapLibre init serialization missing "+token)
    return source

def write_atomic(path: Path, content: str) -> None:
    mode=stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    fd,temp=tempfile.mkstemp(prefix=path.name+".",suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8",newline="") as stream: stream.write(content)
        os.chmod(temp,mode);os.replace(temp,path)
    except Exception:
        try: os.unlink(temp)
        except OSError: pass
        raise

def patch_dir(root: Path) -> bool:
    path=root/"js/maplibre-adapter.js"
    if not path.is_file(): raise FileNotFoundError(str(path))
    before=path.read_text(encoding="utf-8")
    after=patch_adapter(before)
    if before==after:return False
    write_atomic(path,after)
    return True

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir",required=True,type=Path)
    args=parser.parse_args()
    changed=patch_dir(args.app_dir)
    print("MapLibre init serialization patch "+("applied" if changed else "already applied"))

if __name__=="__main__":
    main()
