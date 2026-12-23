#!/usr/bin/env python3
"""Add privacy-safe GPS/map/build/boot diagnostic probes to a Run #169 candidate."""
from __future__ import annotations
import argparse, os, stat, tempfile
from pathlib import Path

PROBE_BLOCK = r'''
  // Strict diagnostic allow-list. Only bounded integers, booleans and fixed enums/IDs pass.
  const probeSchema = Object.freeze({
    gps: Object.freeze({
      callbacks: "counter", lastAgeMs: "nullableInt", accuracyM: "nullableInt",
      accepted: "counter", rejected: "counter", lastErrorCode: "gpsError",
      permission: ["granted", "prompt", "denied", "unsupported"],
      branch: ["region", "maplibre", "legacy", "none"]
    }),
    map: Object.freeze({
      ready: "boolean", mapLibreHidden: "boolean", legacyCanvasVisible: "boolean",
      gpsSource: "boolean", gpsLayer: "boolean", gpsDirectionLayer: "boolean",
      lastSetGpsAgeMs: "nullableInt", markerOnScreen: "nullableBoolean",
      markerRendered: "nullableBoolean",
      distanceBucket: ["unknown", "<100m", "<1km", "<10km", ">=10km"],
      zoom: "zoom", followHeading: "boolean"
    }),
    build: Object.freeze({
      runtimeBuildId: "buildId", packageBuildId: "buildId",
      swBuildId: "buildId", swCache: "cacheName",
      swController: "boolean", consistent: "boolean"
    }),
    boot: Object.freeze({
      lastPhase: ["none", "fetch", "decompress", "parse", "convert", "poi",
        "addresses", "tiles", "complete", "failed", "invalid-marker",
        "storage-unavailable", "unknown"],
      failureCount: "counter",
      startupKind: ["normal", "safe", "retry"]
    })
  });
  const probes = {
    gps: { callbacks: 0, lastAgeMs: null, accuracyM: null, accepted: 0, rejected: 0,
      lastErrorCode: null, permission: "prompt", branch: "none" },
    map: { ready: false, mapLibreHidden: true, legacyCanvasVisible: false,
      gpsSource: false, gpsLayer: false, gpsDirectionLayer: false, lastSetGpsAgeMs: null,
      markerOnScreen: null, markerRendered: null, distanceBucket: "unknown", zoom: 0,
      followHeading: false },
    build: { runtimeBuildId: "unknown", packageBuildId: "unknown", swBuildId: "unknown",
      swCache: "unknown", swController: false, consistent: false },
    boot: { lastPhase: "none", failureCount: 0, startupKind: "normal" }
  };
  function validProbeValue(rule, value) {
    if (Array.isArray(rule)) return rule.includes(value);
    if (rule === "boolean") return typeof value === "boolean";
    if (rule === "counter") return Number.isSafeInteger(value) && value >= 0 && value <= 2147483647;
    if (rule === "nullableInt") return value === null ||
      (Number.isSafeInteger(value) && value >= 0 && value <= 2147483647);
    if (rule === "nullableBoolean") return value === null || typeof value === "boolean";
    if (rule === "gpsError") return value === null || value === 1 || value === 2 || value === 3;
    if (rule === "zoom") return Number.isFinite(value) && value >= 0 && value <= 24 &&
      Math.abs(value * 10 - Math.round(value * 10)) < 1e-7;
    if (rule === "buildId") return value === "unknown" ||
      (typeof value === "string" && /^[0-9a-f]{12}$/.test(value));
    if (rule === "cacheName") return value === "unknown" ||
      (typeof value === "string" && /^iphone-navi-shell-(?:[0-9a-f]{12}|dev)$/.test(value));
    return false;
  }
  function setProbe(group, key, value) {
    try {
      const groupSchema = probeSchema[group];
      if (!groupSchema || !Object.prototype.hasOwnProperty.call(groupSchema, key)) return false;
      if (!validProbeValue(groupSchema[key], value)) return false;
      probes[group][key] = value;
      renderProbeOutput();
      return true;
    } catch (_) { return false; }
  }
  function probeSnapshot() {
    return {
      gps: { ...probes.gps },
      map: { ...probes.map },
      build: { ...probes.build },
      boot: { ...probes.boot }
    };
  }
  function markerFailureReason(snapshot) {
    const gps = snapshot.gps, map = snapshot.map;
    if (gps.callbacks === 0) return "no-callback";
    if (gps.branch === "legacy") return "branch-not-maplibre";
    if (!map.ready) return "map-not-ready";
    if (!map.gpsLayer) return "layer-missing";
    if (map.markerOnScreen === false) return "off-screen";
    if (map.markerRendered !== true) return "not-rendered";
    return "none";
  }
  function probeText() {
    const s = probeSnapshot();
    const gpsOk = s.gps.callbacks > 0 && Number.isSafeInteger(s.gps.accuracyM);
    const markerOk = s.map.gpsLayer === true && s.map.markerRendered === true;
    return [
      "iPhone NAVI 診断（個人情報なし）",
      "GPS取得: " + (gpsOk ? "OK" : "NG") +
        " · callbacks=" + s.gps.callbacks + " · accuracyM=" + (s.gps.accuracyM === null ? "unknown" : s.gps.accuracyM) +
        " · lastAgeMs=" + (s.gps.lastAgeMs === null ? "unknown" : s.gps.lastAgeMs),
      "GPS判定: accepted=" + s.gps.accepted + " · rejected=" + s.gps.rejected +
        " · permission=" + s.gps.permission + " · errorCode=" + (s.gps.lastErrorCode === null ? "none" : s.gps.lastErrorCode) +
        " · branch=" + s.gps.branch,
      "マーカー描画: " + (markerOk ? "OK" : "NG") + " · reason=" + markerFailureReason(s),
      "Map: ready=" + s.map.ready + " · mapLibreHidden=" + s.map.mapLibreHidden +
        " · legacyCanvasVisible=" + s.map.legacyCanvasVisible + " · gpsSource=" + s.map.gpsSource +
        " · gpsLayer=" + s.map.gpsLayer + " · gpsDirectionLayer=" + s.map.gpsDirectionLayer,
      "Map view: markerOnScreen=" + s.map.markerOnScreen + " · markerRendered=" + s.map.markerRendered +
        " · distanceBucket=" + s.map.distanceBucket + " · zoom=" + s.map.zoom +
        " · followHeading=" + s.map.followHeading + " · lastSetGpsAgeMs=" + s.map.lastSetGpsAgeMs,
      "Build: runtime=" + s.build.runtimeBuildId + " · package=" + s.build.packageBuildId +
        " · SW=" + s.build.swBuildId + " · cache=" + s.build.swCache +
        " · controller=" + s.build.swController + " · consistent=" + s.build.consistent,
      "Boot: phase=" + s.boot.lastPhase + " · failures=" + s.boot.failureCount +
        " · startup=" + s.boot.startupKind
    ].join("\n");
  }
  function renderProbeOutput() {
    try {
      const panel = document.getElementById("diagnosticsPanel");
      if (!panel || !panel.open) return;
      const output = document.getElementById("gpsDiagnosticsOutput");
      if (output) output.textContent = probeText();
    } catch (_) {}
  }
  function refreshGpsDiagnostics() {
    try {
      const adapter = window.NaviMapLibre;
      const detail = adapter && typeof adapter.getGpsDiagnostics === "function"
        ? adapter.getGpsDiagnostics() : null;
      const mapNode = document.getElementById("mapLibre");
      const legacyNode = document.getElementById("mapCanvas");
      const visible = node => !!node && !node.hidden &&
        node.style?.visibility !== "hidden" && node.style?.display !== "none";
      setProbe("map", "ready", !!detail?.ready);
      setProbe("map", "mapLibreHidden", !visible(mapNode));
      setProbe("map", "legacyCanvasVisible", visible(legacyNode));
      for (const key of ["gpsSource", "gpsLayer", "gpsDirectionLayer",
        "lastSetGpsAgeMs", "markerOnScreen", "markerRendered", "distanceBucket", "zoom", "followHeading"]) {
        if (detail && Object.prototype.hasOwnProperty.call(detail, key)) setProbe("map", key, detail[key]);
      }
      renderProbeOutput();
    } catch (_) {}
  }
  async function refreshBuildProbes() {
    const runtimeId = typeof window.NAVI_BUILD_ID === "string" && /^[0-9a-f]{12}$/.test(window.NAVI_BUILD_ID)
      ? window.NAVI_BUILD_ID : "unknown";
    setProbe("build", "runtimeBuildId", runtimeId);
    const controller = !!(navigator.serviceWorker && navigator.serviceWorker.controller);
    setProbe("build", "swController", controller);
    let packageId = "unknown";
    try {
      const response = await fetch("./data/build-info.json", { cache: "no-store" });
      if (response.ok) {
        const info = await response.json();
        if (info && typeof info.buildId === "string" && /^[0-9a-f]{12}$/.test(info.buildId))
          packageId = info.buildId;
      }
    } catch (_) {}
    setProbe("build", "packageBuildId", packageId);
    let swId = "unknown", swCache = "unknown";
    if (controller && typeof MessageChannel === "function") {
      try {
        const channel = new MessageChannel();
        await new Promise(resolve => {
          let finished = false;
          const done = () => { if (!finished) { finished = true; channel.port1.close(); resolve(); } };
          const timeout = setTimeout(done, 1200);
          channel.port1.onmessage = event => {
            const data = event && event.data;
            if (data && data.type === "build-info" &&
                typeof data.buildId === "string" && /^[0-9a-f]{12}$/.test(data.buildId) &&
                typeof data.cache === "string" && /^iphone-navi-shell-(?:[0-9a-f]{12}|dev)$/.test(data.cache)) {
              swId = data.buildId;
              swCache = data.cache;
            }
            clearTimeout(timeout);
            done();
          };
          try { controller.postMessage({ type: "get-build" }, [channel.port2]); }
          catch (_) { clearTimeout(timeout); done(); }
        });
      } catch (_) {}
    }
    setProbe("build", "swBuildId", swId);
    setProbe("build", "swCache", swCache);
    setProbe("build", "consistent", runtimeId !== "unknown" && packageId !== "unknown" &&
      swId !== "unknown" && runtimeId === packageId && packageId === swId);
    renderProbeOutput();
  }
  async function copyProbes() {
    const text = probeText();
    try {
      if (!navigator.clipboard || typeof navigator.clipboard.writeText !== "function") return false;
      await navigator.clipboard.writeText(text);
      return true;
    } catch (_) { return false; }
  }
'''

def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise ValueError(f"{label}: expected one exact source anchor, found {count}")
    return source.replace(old, new, 1)

def patch_diagnostics(source: str) -> str:
    if "const probeSchema = Object.freeze({" not in source:
        source = replace_once(source, "  const stats = Object.create(null);",
                              "  const stats = Object.create(null);\n" + PROBE_BLOCK,
                              "insert diagnostic probes")
    render_anchor = '      const heap = document.getElementById("diagnosticsHeap");'
    render_insert = '      renderProbeOutput();\n' + render_anchor
    if render_insert not in source:
        source = replace_once(source, render_anchor, render_insert, "render GPS diagnostics")
    old_listener = '  if (panel) panel.addEventListener("toggle", () => { if (panel.open) refresh(); });'
    new_listener = '''  if (panel) panel.addEventListener("toggle", () => {
    if (panel.open) { refresh(); refreshGpsDiagnostics(); refreshBuildProbes(); }
  });
  if (window.addEventListener) window.addEventListener("navi:gps-diagnostics", refreshGpsDiagnostics);
  if (navigator.serviceWorker && typeof navigator.serviceWorker.addEventListener === "function")
    navigator.serviceWorker.addEventListener("controllerchange", refreshBuildProbes);
  const copyGpsButton = document.getElementById("copyGpsDiagnostics");
  if (copyGpsButton) copyGpsButton.addEventListener("click", async () => {
    const copied = await copyProbes();
    copyGpsButton.textContent = copied ? "診断をコピーしました" : "コピーできません（HTTPS/権限を確認）";
  });
  refreshGpsDiagnostics();
  refreshBuildProbes();'''
    if old_listener in source:
        source = source.replace(old_listener, new_listener, 1)
    elif "window.addEventListener(\"navi:gps-diagnostics\"" not in source:
        raise ValueError("diagnostics event listener anchor missing")
    old_export = '  window.NaviDiagnostics = Object.freeze({ measure, measureAsync, snapshot, refresh });'
    new_export = '  window.NaviDiagnostics = Object.freeze({ measure, measureAsync, snapshot, refresh, setProbe, probeSnapshot, refreshGpsDiagnostics, refreshBuildProbes, copyProbes });'
    source = replace_once(source, old_export, new_export, "export probe API")
    if "function setProbe(group, key, value)" not in source or "function copyProbes()" not in source:
        raise ValueError("diagnostic probe API incomplete")
    return source

ADAPTER_STATE = '''
  let lastGpsPosition = null, lastGpsSetAt = null;
  let lastMarkerOnScreen = null, lastMarkerRendered = null, pendingGpsIdleHandler = null;
'''
ADAPTER_FUNCTIONS = r'''
  function gpsDistanceBucket() {
    if (!map || !lastGpsPosition) return "unknown";
    try {
      const center = map.getCenter();
      const toRad = value => value * Math.PI / 180;
      const lat1 = toRad(center.lat), lat2 = toRad(lastGpsPosition.lat);
      const dLat = lat2 - lat1, dLon = toRad(lastGpsPosition.lon - center.lng);
      const a = Math.sin(dLat / 2) ** 2 +
        Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLon / 2) ** 2;
      const meters = 6371000 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
      if (meters < 100) return "<100m";
      if (meters < 1000) return "<1km";
      if (meters < 10000) return "<10km";
      return ">=10km";
    } catch (_) { return "unknown"; }
  }

  function getGpsDiagnostics() {
    const gpsSource = !!(map && map.getSource("gps-point"));
    const gpsLayer = !!(map && map.getLayer("gps-point"));
    const gpsDirectionLayer = !!(map && map.getLayer("gps-direction"));
    let zoom = 0;
    try { if (map && ready) zoom = Math.round(map.getZoom() * 10) / 10; } catch (_) {}
    const now = Date.now();
    return Object.freeze({
      ready: !!map && ready,
      gpsSource,
      gpsLayer,
      gpsDirectionLayer,
      lastSetGpsAgeMs: Number.isFinite(lastGpsSetAt) ? Math.max(0, Math.round(now - lastGpsSetAt)) : null,
      markerOnScreen: lastMarkerOnScreen,
      markerRendered: lastMarkerRendered,
      distanceBucket: gpsDistanceBucket(),
      zoom,
      followHeading: !!state.followHeading
    });
  }

  function updateGpsMarkerRender() {
    if (!map || !ready || !lastGpsPosition) {
      lastMarkerOnScreen = false;
      lastMarkerRendered = false;
      return;
    }
    try {
      const point = map.project([lastGpsPosition.lon, lastGpsPosition.lat]);
      const container = map.getContainer();
      const width = container.clientWidth, height = container.clientHeight;
      lastMarkerOnScreen = !!point && Number.isFinite(point.x) && Number.isFinite(point.y) &&
        point.x >= 0 && point.y >= 0 && point.x <= width && point.y <= height;
      if (!lastMarkerOnScreen || !map.getLayer("gps-point")) {
        lastMarkerRendered = false;
      } else {
        const features = map.queryRenderedFeatures(point, { layers: ["gps-point"] });
        lastMarkerRendered = Array.isArray(features) && features.length > 0;
      }
    } catch (_) {
      lastMarkerOnScreen = false;
      lastMarkerRendered = false;
    }
    try { window.dispatchEvent(new Event("navi:gps-diagnostics")); } catch (_) {}
  }

  function scheduleGpsMarkerRenderProbe() {
    if (!map || typeof map.once !== "function") {
      updateGpsMarkerRender();
      return;
    }
    if (pendingGpsIdleHandler && typeof map.off === "function") {
      try { map.off("idle", pendingGpsIdleHandler); } catch (_) {}
    }
    pendingGpsIdleHandler = () => {
      pendingGpsIdleHandler = null;
      updateGpsMarkerRender();
    };
    map.once("idle", pendingGpsIdleHandler);
  }
'''
def patch_adapter(source: str) -> str:
    if "function getGpsDiagnostics()" not in source:
        source = replace_once(source, "  const BUILDING_LAYER_ID = \"offline-3d-buildings\";",
                              "  const BUILDING_LAYER_ID = \"offline-3d-buildings\";\n" + ADAPTER_STATE,
                              "add private GPS diagnostics state")
        source = replace_once(source, '  function setGps(lon, lat, heading = null, speedMps = null) {\n    if (!map || !ready) return;',
                              '  function setGps(lon, lat, heading = null, speedMps = null) {\n    if (!map || !ready) return;\n    lastGpsPosition = { lon, lat };\n    lastGpsSetAt = Date.now();\n    lastMarkerOnScreen = null;\n    lastMarkerRendered = null;',
                              "capture private last GPS fix")
        source = replace_once(source, "    map.easeTo(camera);\n  }\n\n  function setViewMode(mode) {",
                              "    scheduleGpsMarkerRenderProbe();\n    map.easeTo(camera);\n  }\n\n" + ADAPTER_FUNCTIONS + "\n  function setViewMode(mode) {",
                              "add MapLibre GPS diagnostics")
        source = replace_once(source, "    zoomBy, resetNorth, isReady, getState };",
                              "    zoomBy, resetNorth, isReady, getState, getGpsDiagnostics };",
                              "export read-only GPS diagnostic accessor")
    if "function getGpsDiagnostics()" not in source or "queryRenderedFeatures(point" not in source:
        raise ValueError("MapLibre GPS diagnostic accessor incomplete")
    return source

APP_HELPERS = r'''
  const gpsDiagnosticState = {
    callbacks: 0, accepted: 0, rejected: 0, lastAgeMs: null, accuracyM: null,
    lastErrorCode: null, permission: "prompt", branch: "none"
  };
  function setGpsProbe(key, value) {
    try { if (typeof stageDiagnostics.setProbe === "function") stageDiagnostics.setProbe("gps", key, value); } catch (_) {}
  }
  function publishGpsProbeState() {
    for (const key of ["callbacks", "accepted", "rejected", "lastAgeMs", "accuracyM",
      "lastErrorCode", "permission", "branch"]) setGpsProbe(key, gpsDiagnosticState[key]);
  }
  function recordGpsDiagnostic(raw, filtered) {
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
  }
  function recordGpsDiagnosticError(error) {
    const code = Number(error && error.code);
    gpsDiagnosticState.lastErrorCode = code === 1 || code === 2 || code === 3 ? code : null;
    if (code === 1) gpsDiagnosticState.permission = "denied";
    publishGpsProbeState();
  }
  async function refreshGpsPermissionDiagnostic() {
    if (!navigator.geolocation) {
      gpsDiagnosticState.permission = "unsupported";
      publishGpsProbeState();
      return;
    }
    if (!navigator.permissions || typeof navigator.permissions.query !== "function") {
      gpsDiagnosticState.permission = "prompt";
      publishGpsProbeState();
      return;
    }
    try {
      const permission = await navigator.permissions.query({ name: "geolocation" });
      const value = permission && ["granted", "prompt", "denied"].includes(permission.state)
        ? permission.state : "prompt";
      gpsDiagnosticState.permission = value;
      publishGpsProbeState();
      if (permission && typeof permission.addEventListener === "function")
        permission.addEventListener("change", () => {
          gpsDiagnosticState.permission = ["granted", "prompt", "denied"].includes(permission.state)
            ? permission.state : "prompt";
          publishGpsProbeState();
        });
    } catch (_) {
      gpsDiagnosticState.permission = "prompt";
      publishGpsProbeState();
    }
  }
  function refreshBootProbe(startupKind) {
    try {
      const raw = localStorage.getItem("iphone-navi:graph-boot:v1");
      const marker = raw ? JSON.parse(raw) : null;
      const allowed = ["none", "fetch", "decompress", "parse", "convert", "poi",
        "addresses", "tiles", "complete", "failed", "invalid-marker", "storage-unavailable"];
      const phase = marker && typeof marker.phase === "string" && allowed.includes(marker.phase)
        ? marker.phase : (marker ? "unknown" : "none");
      const rawCount = Number(localStorage.getItem("iphone-navi:graph-boot-failures:v1"));
      if (typeof stageDiagnostics.setProbe === "function") {
        stageDiagnostics.setProbe("boot", "lastPhase", phase);
        stageDiagnostics.setProbe("boot", "failureCount",
          Number.isSafeInteger(rawCount) && rawCount >= 0 ? rawCount : 0);
        stageDiagnostics.setProbe("boot", "startupKind", startupKind);
      }
    } catch (_) {
      try {
        stageDiagnostics.setProbe("boot", "lastPhase", "storage-unavailable");
        stageDiagnostics.setProbe("boot", "failureCount", 0);
        stageDiagnostics.setProbe("boot", "startupKind", startupKind);
      } catch (_) {}
    }
  }
  refreshGpsPermissionDiagnostic();
'''
def patch_app(source: str) -> str:
    if "const gpsDiagnosticState =" not in source:
        source = replace_once(source,
          '  const $=id=>document.getElementById(id);',
          APP_HELPERS + '\n  const $=id=>document.getElementById(id);',
          "insert app-side safe GPS probe counters")
    if "recordGpsDiagnostic(raw, filtered);" not in source:
        source = replace_once(source,
          '    const filtered=gpsFilter.push(raw);',
          '    const filtered=gpsFilter.push(raw);\n    recordGpsDiagnostic(raw, filtered);',
          "count GPS callbacks and filter outcomes")
    speed_line = '    $("speed").textContent=p.speed==null?"--":Math.round(p.speed*3.6);'
    speed_insert = '    if (typeof stageDiagnostics.refreshGpsDiagnostics === "function") stageDiagnostics.refreshGpsDiagnostics();\n' + speed_line
    if speed_insert not in source:
        source = replace_once(source, speed_line, speed_insert,
                              "refresh MapLibre marker probes after GPS dispatch")
    old_gps_error = '    watching=NaviGPS.start(handleGpsPosition,e=>status("GPSエラー: "+e.message));'
    new_gps_error = '    watching=NaviGPS.start(handleGpsPosition,e=>{recordGpsDiagnosticError(e);status("GPSエラー: "+e.message);});\n    refreshGpsPermissionDiagnostic();'
    source = replace_once(source, old_gps_error, new_gps_error,
                          "capture enum GPS error and permission")
    old_phase = '    graphBootAttempt.phase = phase;'
    new_phase = '    graphBootAttempt.phase = phase;\n    refreshBootProbe(graphBootSafeMode ? "safe" : "normal");'
    source = replace_once(source, old_phase, new_phase, "publish boot phase")
    old_safe = '    graphBootSafeMode = true;\n    recordGraphBootFailure(graphBootAttempt);'
    new_safe = '    graphBootSafeMode = true;\n    recordGraphBootFailure(graphBootAttempt);\n    refreshBootProbe("safe");'
    source = replace_once(source, old_safe, new_safe, "publish safe boot state")
    old_retry = '    retryGraphBootButton.disabled = true;'
    new_retry = '    retryGraphBootButton.disabled = true;\n    refreshBootProbe("retry");'
    source = replace_once(source, old_retry, new_retry, "publish retry boot state")
    old_initial = '  if (priorGraphBootAttempt) {'
    new_initial = '  refreshBootProbe(priorGraphBootAttempt ? "safe" : "normal");\n  if (priorGraphBootAttempt) {'
    source = replace_once(source, old_initial, new_initial, "publish initial boot state")
    if "recordGpsDiagnostic(raw, filtered)" not in source or "refreshBootProbe(" not in source:
        raise ValueError("app diagnostic probe hooks incomplete")
    return source

HTML_ADD = '''      <p class="note">GPS取得とマーカー描画を分けて判定します。座標・住所・検索語・目的地・経路は表示・コピーしません。</p>
      <pre id="gpsDiagnosticsOutput">GPS診断を初期化しています…</pre>
      <button id="copyGpsDiagnostics" type="button">診断をコピー</button>
'''
def patch_index(source: str) -> str:
    if 'id="gpsDiagnosticsOutput"' not in source:
        source = replace_once(source,
          '      <pre id="diagnosticsOutput">計測データはまだありません。</pre>',
          '      <pre id="diagnosticsOutput">計測データはまだありません。</pre>\n' + HTML_ADD.rstrip(),
          "add GPS diagnostics panel")
    return source

def write_atomic(path: Path, content: str) -> None:
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(content)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except Exception:
        try: os.unlink(tmp)
        except OSError: pass
        raise

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--app-dir", required=True, type=Path)
    a = p.parse_args()
    root = a.app_dir
    targets = {
      "js/stage-diagnostics.js": (patch_diagnostics, root / "js/stage-diagnostics.js"),
      "js/maplibre-adapter.js": (patch_adapter, root / "js/maplibre-adapter.js"),
      "js/app.js": (patch_app, root / "js/app.js"),
      "index.html": (patch_index, root / "index.html")
    }
    for label, (fn, path) in targets.items():
        if not path.is_file(): raise SystemExit("Missing " + label)
        before = path.read_text(encoding="utf-8")
        try: after = fn(before)
        except ValueError as e: raise SystemExit(label + ": " + str(e)) from e
        if after != before: write_atomic(path, after)
    print("Applied privacy-safe GPS/map/build/boot diagnostic overlay")

if __name__ == "__main__":
    main()
