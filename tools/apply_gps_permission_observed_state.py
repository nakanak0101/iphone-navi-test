#!/usr/bin/env python3
"""Make Geolocation results authoritative and keep Permissions API advisory only."""
from __future__ import annotations
import argparse, os, stat, tempfile
from pathlib import Path

OLD_DIAG_STATE = '''  const gpsDiagnosticState = {
    callbacks: 0, accepted: 0, rejected: 0, lastAgeMs: null, accuracyM: null,
    lastErrorCode: null, permission: "prompt", branch: "none", state: "idle"
  };'''
NEW_DIAG_STATE = '''  const gpsDiagnosticState = {
    callbacks: 0, accepted: 0, rejected: 0, lastAgeMs: null, accuracyM: null,
    lastErrorCode: null, permission: "prompt", permissionApi: "unknown",
    permissionMismatch: false, recentEvents: [],
    branch: "none", state: "idle"
  };
  const gpsEventHistory = [];
  const gpsSessionStartedAt = Date.now();
  let gpsLastAcceptedAt = 0;
  let gpsLastActualPermissionState = "unknown";
  let gpsLastActualPermissionAt = 0;
  let gpsLastPermissionAttemptAt = 0;

  function refreshGpsPermissionMismatch() {
    const recent = gpsLastActualPermissionAt > 0 &&
      Date.now() - gpsLastActualPermissionAt <= 30000;
    const apiKnown = gpsPermissionApiState === "granted" || gpsPermissionApiState === "denied";
    const actualKnown = gpsLastActualPermissionState === "granted" ||
      gpsLastActualPermissionState === "denied";
    gpsDiagnosticState.permissionMismatch = !!(recent && apiKnown && actualKnown &&
      gpsPermissionApiState !== gpsLastActualPermissionState);
    setGpsProbe("permissionMismatch", gpsDiagnosticState.permissionMismatch);
  }

  function recordGpsEvent(kind, code = null) {
    const allowed = ["request", "fix", "filtered", "error", "permission", "stop", "watchdog"];
    if (!allowed.includes(kind)) return;
    const ageSec = Math.max(0, Math.min(86400,
      Math.round((Date.now() - gpsSessionStartedAt) / 1000)));
    const event = {
      kind,
      ageSec,
      code: code === 1 || code === 2 || code === 3 ? code : null
    };
    gpsEventHistory.push(event);
    if (gpsEventHistory.length > 10) gpsEventHistory.shift();
    gpsDiagnosticState.recentEvents = gpsEventHistory.map(item => ({
      kind: item.kind, ageSec: item.ageSec, code: item.code
    }));
    setGpsProbe("recentEvents", gpsDiagnosticState.recentEvents);
  }'''

OLD_PUBLISH = '''    for (const key of ["callbacks", "accepted", "rejected", "lastAgeMs", "accuracyM",
      "lastErrorCode", "permission", "branch", "state"]) setGpsProbe(key, gpsDiagnosticState[key]);'''
NEW_PUBLISH = '''    for (const key of ["callbacks", "accepted", "rejected", "lastAgeMs", "accuracyM",
      "lastErrorCode", "permission", "permissionApi", "permissionMismatch", "recentEvents",
      "branch", "state"]) setGpsProbe(key, gpsDiagnosticState[key]);'''

OLD_RECORD_DIAG = '''  function recordGpsDiagnostic(raw, filtered) {
    gpsDiagnosticState.callbacks++;
    gpsDiagnosticState.lastAgeMs = Number.isFinite(raw?.timestamp)
      ? Math.max(0, Math.round(Date.now() - raw.timestamp)) : null;
    gpsDiagnosticState.accuracyM = Number.isFinite(raw?.accuracy) && raw.accuracy >= 0
      ? Math.round(raw.accuracy) : null;
    if (filtered && filtered.accepted) gpsDiagnosticState.accepted++;
    else gpsDiagnosticState.rejected++;
    gpsDiagnosticState.branch = graph.region ? "region" :
      (NaviMapLibre.isReady() ? "maplibre" : "legacy");
    publishGpsProbeState();
  }'''
NEW_RECORD_DIAG = '''  function recordGpsDiagnostic(raw, filtered) {
    gpsDiagnosticState.callbacks++;
    gpsDiagnosticState.lastAgeMs = Number.isFinite(raw?.timestamp)
      ? Math.max(0, Math.round(Date.now() - raw.timestamp)) : null;
    gpsDiagnosticState.accuracyM = Number.isFinite(raw?.accuracy) && raw.accuracy >= 0
      ? Math.round(raw.accuracy) : null;
    if (filtered && filtered.accepted) {
      gpsDiagnosticState.accepted++;
      gpsLastAcceptedAt = Date.now();
      gpsLastActualPermissionState = "granted";
      gpsLastActualPermissionAt = gpsLastAcceptedAt;
      gpsDiagnosticState.permission = "granted";
      recordGpsEvent("fix");
    } else {
      gpsDiagnosticState.rejected++;
      recordGpsEvent("filtered");
    }
    gpsDiagnosticState.branch = graph.region ? "region" :
      (NaviMapLibre.isReady() ? "maplibre" : "legacy");
    refreshGpsPermissionMismatch();
    publishGpsProbeState();
  }'''

OLD_RECORD_ERROR = '''  function recordGpsDiagnosticError(error) {
    const code = Number(error && error.code);
    gpsDiagnosticState.lastErrorCode = code === 1 || code === 2 || code === 3 ? code : null;
    if (code === 1) gpsDiagnosticState.permission = "denied";
    publishGpsProbeState();
  }'''
NEW_RECORD_ERROR = '''  function recordGpsDiagnosticError(error) {
    const code = Number(error && error.code);
    gpsDiagnosticState.lastErrorCode = code === 1 || code === 2 || code === 3 ? code : null;
    if (code === 1) {
      gpsDiagnosticState.permission = "denied";
      gpsLastActualPermissionState = "denied";
      gpsLastActualPermissionAt = Date.now();
    }
    recordGpsEvent("error", code);
    refreshGpsPermissionMismatch();
    publishGpsProbeState();
  }'''

OLD_APPLY_PERMISSION = '''  function applyGpsPermissionState(permissionState) {
    const value = ["granted", "prompt", "denied"].includes(permissionState)
      ? permissionState : "prompt";
    gpsPermissionApiState = value;
    gpsDiagnosticState.permission = value;
    if (value === "denied") {
      if (watching) handleGpsWatchError({ code: 1 });
      else if (userWantsGps) {
        gpsPermissionDenied = true;
        setGpsState("denied");
        status(GPS_PERMISSION_GUIDANCE);
      }
    } else if (value === "granted" && userWantsGps && !watching) {
      gpsPermissionDenied = false;
      startGpsWatch({ userInitiated: false });
    }
    publishGpsProbeState();
  }'''
NEW_APPLY_PERMISSION = '''  function applyGpsPermissionState(permissionState) {
    const value = ["granted", "prompt", "denied"].includes(permissionState)
      ? permissionState : "unknown";
    gpsPermissionApiState = value;
    gpsDiagnosticState.permissionApi = value;
    // Permissions API is advisory. Only a real Geolocation result may grant or deny GPS.
    recordGpsEvent("permission");
    refreshGpsPermissionMismatch();
    if (value === "granted" && userWantsGps && !watching) {
      startGpsWatch({ userInitiated: false });
    }
    publishGpsProbeState();
  }'''

OLD_NO_GEO = '''      gpsPermissionApiState = "unsupported";
      gpsDiagnosticState.permission = "unsupported";
      publishGpsProbeState();'''
NEW_NO_GEO = '''      gpsPermissionApiState = "unsupported";
      gpsDiagnosticState.permissionApi = "unsupported";
      if (gpsLastActualPermissionState === "unknown") gpsDiagnosticState.permission = "unsupported";
      refreshGpsPermissionMismatch();
      publishGpsProbeState();'''
OLD_NO_PERMISSIONS = '''      gpsPermissionApiState = "unknown";
      gpsDiagnosticState.permission = "prompt";
      publishGpsProbeState();'''
NEW_NO_PERMISSIONS = '''      gpsPermissionApiState = "unknown";
      gpsDiagnosticState.permissionApi = "unknown";
      refreshGpsPermissionMismatch();
      publishGpsProbeState();'''

OLD_RESTART_DENIED = '''    if (gpsPermissionApiState === "denied") return false;
'''
OLD_START_DENIED = '''    if (gpsPermissionApiState === "denied") {
      gpsPermissionDenied = true;
      setGpsState("denied");
      status(GPS_PERMISSION_GUIDANCE);
      return false;
    }
'''
NEW_START_DENIED = '''    if (gpsPermissionApiState === "denied") {
      const now = Date.now();
      if (gpsLastPermissionAttemptAt > 0 && now - gpsLastPermissionAttemptAt < 10000) {
        status("位置情報の再要求は10秒に1回までです。少し待ってからもう一度お試しください");
        return false;
      }
      gpsLastPermissionAttemptAt = now;
    }
'''
OLD_LOCATE_DENIED = '''    if (gpsPermissionApiState === "denied") {
      userWantsGps = true;
      gpsPermissionDenied = true;
      setGpsState("denied");
      status(GPS_PERMISSION_GUIDANCE);
      return;
    }
'''
OLD_STOP = '''  function stopGpsWatch(announce = true) {
    userWantsGps = false;
    NaviGPS.stop();'''
NEW_STOP = '''  function stopGpsWatch(announce = true) {
    userWantsGps = false;
    recordGpsEvent("stop");
    NaviGPS.stop();'''
OLD_START_REQUEST = '''    const started = NaviGPS.start(handleGpsPosition, handleGpsWatchError);'''
NEW_START_REQUEST = '''    recordGpsEvent("request");
    const started = NaviGPS.start(handleGpsPosition, handleGpsWatchError);'''

def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise ValueError(f"{label}: expected one exact anchor, found {count}")
    return source.replace(old, new, 1)

def replace_expected(source: str, old: str, new: str, expected: int, label: str) -> str:
    count=source.count(old)
    if count!=expected:
        raise ValueError(f"{label}: expected {expected} exact anchors, found {count}")
    return source.replace(old,new)

def patch_app(source: str) -> str:
    if "permissionApi" in source and "gpsLastActualPermissionState" in source:
        required=("Permissions API is advisory", "gpsLastAcceptedAt = Date.now()",
                  "gpsLastPermissionAttemptAt < 10000", "recordGpsEvent(\\"fix\\")",
                  "gpsDiagnosticState.permission = \\"granted\\"")
        missing=[item for item in required if item not in source]
        if missing: raise ValueError("partial GPS observed-permission patch: "+", ".join(missing))
        # Normalize older partial candidates as a single deterministic migration.
        source=source.replace(OLD_RESTART_DENIED,"")
        source=source.replace(OLD_LOCATE_DENIED,"")
        source=source.replace(OLD_START_DENIED,NEW_START_DENIED)
        if OLD_RESTART_DENIED in source or OLD_LOCATE_DENIED in source or OLD_START_DENIED in source:
            raise ValueError("legacy Permissions API denial gate remains after normalization")
        return source
    source=replace_once(source,OLD_DIAG_STATE,NEW_DIAG_STATE,"GPS diagnostic state")
    source=replace_once(source,OLD_PUBLISH,NEW_PUBLISH,"GPS diagnostic publishing")
    source=replace_once(source,OLD_RECORD_DIAG,NEW_RECORD_DIAG,"record actual GPS success")
    source=replace_once(source,OLD_RECORD_ERROR,NEW_RECORD_ERROR,"record actual GPS permission error")
    source=replace_once(source,OLD_APPLY_PERMISSION,NEW_APPLY_PERMISSION,"Permissions API advisory behavior")
    source=replace_once(source,OLD_NO_GEO,NEW_NO_GEO,"no-Geolocation diagnostics")
    source=replace_expected(source,OLD_NO_PERMISSIONS,NEW_NO_PERMISSIONS,2,"no-Permissions diagnostics")
    source=source.replace(OLD_RESTART_DENIED,"")  # every API-only watchdog denial gate is removed; real retries are rate-limited in startGpsWatch
    source=replace_once(source,OLD_START_DENIED,NEW_START_DENIED,"rate-limit real GPS retry requests")
    source=replace_once(source,OLD_LOCATE_DENIED,"","allow locate to make an actual GPS request")
    source=replace_once(source,OLD_STOP,NEW_STOP,"record explicit GPS stop")
    source=replace_once(source,OLD_START_REQUEST,NEW_START_REQUEST,"record GPS start request")
    return source

STAGE_SCHEMA_OLD = '''      permission: ["granted", "prompt", "denied", "unsupported"],
      branch: ["region", "maplibre", "legacy", "none"],'''
STAGE_SCHEMA_NEW = '''      permission: ["granted", "prompt", "denied", "unsupported"],
      permissionApi: ["granted", "prompt", "denied", "unsupported", "unknown"],
      permissionMismatch: "boolean",
      recentEvents: "gpsEvents",
      deviceClass: ["iphone", "ipad", "other"],
      iosVersion: "iosVersion",
      launchMode: ["browser", "home-screen", "unknown"],
      branch: ["region", "maplibre", "legacy", "none"],'''

VALID_GPS_EVENTS = '''    if (rule === "gpsEvents") return Array.isArray(value) && value.length <= 10 &&
      value.every(item => item && typeof item === "object" &&
        Object.keys(item).sort().join(",") === "ageSec,code,kind" &&
        ["request", "fix", "filtered", "error", "permission", "stop", "watchdog"].includes(item.kind) &&
        Number.isSafeInteger(item.ageSec) && item.ageSec >= 0 && item.ageSec <= 86400 &&
        (item.code === null || item.code === 1 || item.code === 2 || item.code === 3));
    if (rule === "iosVersion") return value === "unknown" ||
      (typeof value === "string" && /^\\d{1,2}(?:\\.\\d{1,2}){0,2}$/.test(value));
'''

OLD_DEFAULT_GPS = '''      lastErrorCode: null, permission: "prompt", branch: "none", state: "idle" },'''
NEW_DEFAULT_GPS = '''      lastErrorCode: null, permission: "prompt", permissionApi: "unknown", permissionMismatch: false,
      recentEvents: [], deviceClass: "other", iosVersion: "unknown", launchMode: "unknown",
      branch: "none", state: "idle" },'''

OLD_TEXT_GPS = '''        " · permission=" + s.gps.permission + " · errorCode=" + (s.gps.lastErrorCode === null ? "none" : s.gps.lastErrorCode) +
        " · branch=" + s.gps.branch + " · state=" + s.gps.state,'''
NEW_TEXT_GPS = '''        " · permission=" + s.gps.permission + " · API=" + s.gps.permissionApi +
        " · mismatch=" + s.gps.permissionMismatch +
        " · errorCode=" + (s.gps.lastErrorCode === null ? "none" : s.gps.lastErrorCode) +
        " · branch=" + s.gps.branch + " · state=" + s.gps.state,
      "GPS events: " + s.gps.recentEvents.map(item =>
        item.kind + "@" + item.ageSec + "s" + (item.code === null ? "" : "#" + item.code)).join(" · "),
      "Device: " + s.gps.deviceClass + " · iOS=" + s.gps.iosVersion + " · launch=" + s.gps.launchMode,'''

def stage_environment_code() -> str:
    return '''  function detectGpsEnvironment() {
    const nav = typeof navigator !== "undefined" ? navigator : {};
    const ua = typeof nav.userAgent === "string" ? nav.userAgent : "";
    const deviceClass = /iPad/i.test(ua) ? "ipad" : (/iPhone|iPod/i.test(ua) ? "iphone" : "other");
    const match = ua.match(/(?:CPU (?:iPhone )?OS|iPhone OS)\\s+([0-9]+(?:[_\\.][0-9]+){0,2})/i);
    const iosVersion = match ? match[1].replace(/_/g, ".") : "unknown";
    let standalone = nav.standalone === true;
    try { standalone = standalone || !!(window.matchMedia &&
      window.matchMedia("(display-mode: standalone)").matches); } catch (_) {}
    const launchMode = standalone ? "home-screen" : (deviceClass === "other" ? "unknown" : "browser");
    return { deviceClass, iosVersion, launchMode };
  }
  const gpsEnvironment = detectGpsEnvironment();
'''

def patch_stage(source: str) -> str:
    if "permissionApi: [\"granted\"" in source and "gpsEvents" in source:
        required=("permissionMismatch: \"boolean\"","recentEvents: \"gpsEvents\"",
                  "GPS events: ","Device: ","detectGpsEnvironment()")
        missing=[item for item in required if item not in source]
        if missing: raise ValueError("partial GPS diagnostics schema: "+", ".join(missing))
        return source
    source=replace_once(source,STAGE_SCHEMA_OLD,STAGE_SCHEMA_NEW,"GPS diagnostic schema")
    valid_anchor='''    if (rule === "zoom") return Number.isFinite(value)'''
    source=replace_once(source,valid_anchor,VALID_GPS_EVENTS+valid_anchor,"GPS event validator")
    source=replace_once(source,OLD_DEFAULT_GPS,NEW_DEFAULT_GPS,"GPS diagnostic defaults")
    source=replace_once(source,OLD_TEXT_GPS,NEW_TEXT_GPS,"GPS permission and environment diagnostic text")
    env_anchor='''  const probes = {'''
    source=replace_once(source,env_anchor,stage_environment_code()+env_anchor,"GPS environment classifier")
    source=source.replace('''      branch: "none", state: "idle" },''','''      branch: "none", state: "idle",
      deviceClass: gpsEnvironment.deviceClass, iosVersion: gpsEnvironment.iosVersion,
      launchMode: gpsEnvironment.launchMode },''',1)
    return source

def patch_dir(root: Path) -> bool:
    app_path=root/"js/app.js"
    stage_path=root/"js/stage-diagnostics.js"
    for p in (app_path,stage_path):
        if not p.is_file(): raise FileNotFoundError(str(p))
    before_app=app_path.read_text(encoding="utf-8")
    before_stage=stage_path.read_text(encoding="utf-8")
    after_app=patch_app(before_app)
    after_stage=patch_stage(before_stage)
    changed=after_app!=before_app or after_stage!=before_stage
    for path,before,after in ((app_path,before_app,after_app),(stage_path,before_stage,after_stage)):
        if before!=after:
            mode=stat.S_IMODE(path.stat().st_mode)
            fd,tmp=tempfile.mkstemp(prefix=path.name+".",suffix=".tmp",dir=path.parent)
            try:
                with os.fdopen(fd,"w",encoding="utf-8",newline="") as f:f.write(after)
                os.chmod(tmp,mode);os.replace(tmp,path)
            except Exception:
                try:os.unlink(tmp)
                except OSError:pass
                raise
    return changed

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir",required=True,type=Path)
    args=parser.parse_args()
    print("GPS observed-permission patch "+("applied" if patch_dir(args.app_dir) else "already applied"))

if __name__=="__main__": main()
