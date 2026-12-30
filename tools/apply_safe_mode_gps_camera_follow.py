#!/usr/bin/env python3
"""Enable continuous Safe Mode camera follow with user-gesture pause and locate resume."""
from __future__ import annotations
import argparse, os, stat, tempfile
from pathlib import Path

APP_OLD_STATE = "  let safeModeFirstGpsFixPending = false, gpsPermissionDenied = false;"
APP_NEW_STATE = "  let safeModeGpsFollowEnabled = false, gpsPermissionDenied = false;"

APP_START_OLD = '''    const safeModeMap = !graph.region && NaviMapLibre.isReady();
    if (!options.watchdogRestart) {
      safeModeFirstGpsFixPending = safeModeMap;
      if (safeModeMap) NaviMapLibre.resetUserInteraction();
    }'''
APP_START_NEW = '''    const safeModeMap = !graph.region && NaviMapLibre.isReady();
    if (!options.watchdogRestart) {
      safeModeGpsFollowEnabled = safeModeMap;
      if (NaviMapLibre.isReady()) NaviMapLibre.setGpsFollowEnabled(safeModeMap);
      if (safeModeMap) NaviMapLibre.resetUserInteraction();
    }'''

APP_LOCATE_OLD = '''  function locateCurrentPosition() {
    if (watching) {
      if (NaviMapLibre.isReady() && NaviMapLibre.centerOnGps({ zoom: 14 })) {'''
APP_LOCATE_NEW = '''  function locateCurrentPosition() {
    if (watching) {
      if (NaviMapLibre.isReady() && !graph.region) {
        safeModeGpsFollowEnabled = true;
        NaviMapLibre.setGpsFollowEnabled(true);
        NaviMapLibre.resetUserInteraction();
      }
      if (NaviMapLibre.isReady() && NaviMapLibre.centerOnGps({ zoom: 14 })) {'''

APP_GPS_BRANCH_OLD = '''    } else if (NaviMapLibre.isReady()) {
      // Safe Mode updates the marker continuously but only centers on the first fix.
      const shouldCenter = safeModeFirstGpsFixPending &&
        !NaviMapLibre.hasUserInteractedWithMap();
      NaviMapLibre.setGps(p.lon, p.lat, p.heading, p.speed, { center: shouldCenter });
      safeModeFirstGpsFixPending = false;
    } else {'''
APP_GPS_BRANCH_NEW = '''    } else if (NaviMapLibre.isReady()) {
      // Follow every accepted Safe Mode GPS fix until the user gestures on the map.
      const shouldCenter = safeModeGpsFollowEnabled &&
        !NaviMapLibre.hasUserInteractedWithMap();
      NaviMapLibre.setGps(p.lon, p.lat, p.heading, p.speed, { center: shouldCenter });
    } else {'''

APP_STOP_OLD = '''    watching = false;
    safeModeFirstGpsFixPending = false;
    gpsPermissionDenied = false;'''
APP_STOP_NEW = '''    watching = false;
    safeModeGpsFollowEnabled = false;
    if (NaviMapLibre.isReady()) NaviMapLibre.setGpsFollowEnabled(false);
    gpsPermissionDenied = false;'''

APP_DENIED_OLD = '''      gpsPermissionDenied = true;
      safeModeFirstGpsFixPending = false;
      gpsFilter.reset();'''
APP_DENIED_NEW = '''      gpsPermissionDenied = true;
      safeModeGpsFollowEnabled = false;
      if (NaviMapLibre.isReady()) NaviMapLibre.setGpsFollowEnabled(false);
      gpsFilter.reset();'''

APP_ERROR_OLD = '''    watching = false;
    gpsPermissionDenied = false;
    stopGpsWatchdog();'''
APP_ERROR_NEW = '''    watching = false;
    gpsPermissionDenied = false;
    safeModeGpsFollowEnabled = false;
    if (NaviMapLibre.isReady()) NaviMapLibre.setGpsFollowEnabled(false);
    stopGpsWatchdog();'''

APP_START_FAIL_OLD = '''    if (!started && gpsState === "requesting") {
      watching = false;
      setGpsState("error");'''
APP_START_FAIL_NEW = '''    if (!started && gpsState === "requesting") {
      watching = false;
      safeModeGpsFollowEnabled = false;
      if (NaviMapLibre.isReady()) NaviMapLibre.setGpsFollowEnabled(false);
      setGpsState("error");'''

ADAPTER_STATE_OLD = '''  let lastGpsPosition = null, lastGpsSetAt = null;
  let userInteractedWithMap = false;'''
ADAPTER_STATE_NEW = '''  let lastGpsPosition = null, lastGpsSetAt = null;
  let userInteractedWithMap = false;
  let gpsFollowEnabled = false;'''

ADAPTER_INIT_OLD = '''    userInteractedWithMap = false;
    state.buildingsAvailable = false;'''
ADAPTER_INIT_NEW = '''    userInteractedWithMap = false;
    gpsFollowEnabled = false;
    state.buildingsAvailable = false;'''

ADAPTER_DIAG_OLD = '''      distanceBucket: gpsDistanceBucket(),
      zoom,
      followHeading: !!state.followHeading
    });'''
ADAPTER_DIAG_NEW = '''      distanceBucket: gpsDistanceBucket(),
      zoom,
      followHeading: !!state.followHeading,
      cameraFollow: !gpsFollowEnabled ? "off" : (userInteractedWithMap ? "paused" : "following")
    });'''

ADAPTER_METHOD_OLD = '''  function hasUserInteractedWithMap() {
    return userInteractedWithMap;
  }

  function resetUserInteraction() {'''
ADAPTER_METHOD_NEW = '''  function setGpsFollowEnabled(enabled) {
    gpsFollowEnabled = !!enabled;
    return gpsFollowEnabled;
  }

  function hasUserInteractedWithMap() {
    return userInteractedWithMap;
  }

  function resetUserInteraction() {'''

ADAPTER_EXPORT_OLD = '''    hasUserInteractedWithMap, resetUserInteraction };'''
ADAPTER_EXPORT_NEW = '''    hasUserInteractedWithMap, resetUserInteraction, setGpsFollowEnabled };'''

DIAG_RULE_OLD = '''      zoom: "zoom", followHeading: "boolean"'''
DIAG_RULE_NEW = '''      zoom: "zoom", followHeading: "boolean",
      cameraFollow: ["off", "following", "paused"]'''

DIAG_DEFAULT_OLD = '''      markerOnScreen: null, markerRendered: null, distanceBucket: "unknown", zoom: 0,
      followHeading: false },'''
DIAG_DEFAULT_NEW = '''      markerOnScreen: null, markerRendered: null, distanceBucket: "unknown", zoom: 0,
      followHeading: false, cameraFollow: "off" },'''

DIAG_TEXT_OLD = '''         " · followHeading=" + s.map.followHeading + " · lastSetGpsAgeMs=" + s.map.lastSetGpsAgeMs,'''
DIAG_TEXT_NEW = '''         " · followHeading=" + s.map.followHeading + " · cameraFollow=" + s.map.cameraFollow +
         " · lastSetGpsAgeMs=" + s.map.lastSetGpsAgeMs,'''

DIAG_REFRESH_OLD = '''        "lastSetGpsAgeMs", "markerOnScreen", "markerRendered", "distanceBucket", "zoom", "followHeading"]) {'''
DIAG_REFRESH_NEW = '''        "lastSetGpsAgeMs", "markerOnScreen", "markerRendered", "distanceBucket", "zoom", "followHeading", "cameraFollow"]) {'''

def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count=source.count(old)
    if count != 1:
        raise ValueError(f"{label}: expected one exact anchor, found {count}")
    return source.replace(old,new,1)

def patch_app(source: str) -> str:
    if "safeModeGpsFollowEnabled" in source:
        required=("const shouldCenter = safeModeGpsFollowEnabled &&",
                  "NaviMapLibre.setGpsFollowEnabled(true)",
                  "NaviMapLibre.setGpsFollowEnabled(false)")
        missing=[x for x in required if x not in source]
        if missing: raise ValueError("partial Safe Mode camera-follow state migration: "+", ".join(missing))
        if "safeModeFirstGpsFixPending" in source:
            raise ValueError("legacy first-fix state remains in migrated app")
        return source
    source=replace_once(source,APP_OLD_STATE,APP_NEW_STATE,"Safe Mode follow state")
    source=replace_once(source,APP_START_OLD,APP_START_NEW,"enable Safe Mode follow on watch start")
    source=replace_once(source,APP_LOCATE_OLD,APP_LOCATE_NEW,"◎ resumes Safe Mode follow")
    source=replace_once(source,APP_GPS_BRANCH_OLD,APP_GPS_BRANCH_NEW,"center every accepted fix while following")
    source=replace_once(source,APP_STOP_OLD,APP_STOP_NEW,"disable Safe Mode follow on explicit stop")
    source=replace_once(source,APP_DENIED_OLD,APP_DENIED_NEW,"disable follow after permission denial")
    source=replace_once(source,APP_ERROR_OLD,APP_ERROR_NEW,"disable follow after terminal GPS error")
    source=replace_once(source,APP_START_FAIL_OLD,APP_START_FAIL_NEW,"disable follow after failed GPS start")
    if "safeModeFirstGpsFixPending" in source:
        raise ValueError("legacy first-fix-only state remains after follow migration")
    return source

def patch_adapter(source: str) -> str:
    if "cameraFollow:" in source and "setGpsFollowEnabled(enabled)" in source:
        required=("gpsFollowEnabled = false;","cameraFollow: !gpsFollowEnabled ?",
                  "hasUserInteractedWithMap, resetUserInteraction, setGpsFollowEnabled")
        missing=[x for x in required if x not in source]
        if missing: raise ValueError("partial adapter follow diagnostics: "+", ".join(missing))
        return source
    source=replace_once(source,ADAPTER_STATE_OLD,ADAPTER_STATE_NEW,"adapter follow state")
    source=replace_once(source,ADAPTER_INIT_OLD,ADAPTER_INIT_NEW,"reset follow state on new map")
    source=replace_once(source,ADAPTER_DIAG_OLD,ADAPTER_DIAG_NEW,"camera follow diagnostic")
    source=replace_once(source,ADAPTER_METHOD_OLD,ADAPTER_METHOD_NEW,"adapter follow control")
    source=replace_once(source,ADAPTER_EXPORT_OLD,ADAPTER_EXPORT_NEW,"export follow control")
    return source

def patch_diagnostics(source: str) -> str:
    if 'cameraFollow: ["off", "following", "paused"]' in source:
        required=('cameraFollow: "off"', '" · cameraFollow=" + s.map.cameraFollow',
                  '"followHeading", "cameraFollow"')
        missing=[x for x in required if x not in source]
        if missing: raise ValueError("partial camera-follow diagnostics schema: "+", ".join(missing))
        return source
    source=replace_once(source,DIAG_RULE_OLD,DIAG_RULE_NEW,"camera follow allow-list")
    source=replace_once(source,DIAG_DEFAULT_OLD,DIAG_DEFAULT_NEW,"camera follow default")
    source=replace_once(source,DIAG_TEXT_OLD,DIAG_TEXT_NEW,"camera follow display")
    source=replace_once(source,DIAG_REFRESH_OLD,DIAG_REFRESH_NEW,"copy adapter camera follow probe")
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
    targets={
      "js/app.js":(root/"js/app.js",patch_app),
      "js/maplibre-adapter.js":(root/"js/maplibre-adapter.js",patch_adapter),
      "js/stage-diagnostics.js":(root/"js/stage-diagnostics.js",patch_diagnostics),
    }
    updated={}
    for label,(path,transform) in targets.items():
        if not path.is_file(): raise FileNotFoundError("Missing "+label)
        before=path.read_text(encoding="utf-8")
        updated[path]=(before,transform(before))
    changed=any(a!=b for a,b in updated.values())
    for path,(before,after) in updated.items():
        if before!=after: write_atomic(path,after)
    return changed

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir",required=True,type=Path)
    args=parser.parse_args()
    changed=patch_dir(args.app_dir)
    print("Safe Mode continuous GPS camera follow patch "+("applied" if changed else "already applied"))

if __name__=="__main__": main()
