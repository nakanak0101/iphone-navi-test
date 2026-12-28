#!/usr/bin/env python3
"""Add Safe Mode GPS follow policy and turn the map button into a locate action."""
from __future__ import annotations
import argparse
import os
import stat
import tempfile
from pathlib import Path

OLD_ADAPTER_SET_GPS = """  function setGps(lon, lat, heading = null, speedMps = null) {
    if (!map || !ready) return;
    lastGpsPosition = { lon, lat };
    lastGpsSetAt = Date.now();
    lastMarkerOnScreen = null;
    lastMarkerRendered = null;
    const headingIsReliable = window.NaviCamera.isReliableHeading(heading, speedMps);
    const properties = headingIsReliable ? { heading: window.NaviCamera.normalizeBearing(heading) } : {};
    const data = { type: "Feature", geometry: { type: "Point", coordinates: [lon, lat] }, properties };
    if (map.getSource("gps-point")) map.getSource("gps-point").setData(data);
    else {
      map.addSource("gps-point", { type: "geojson", data });
      map.addLayer({ id: "gps-point", type: "circle", source: "gps-point",
        paint: { "circle-radius": 7, "circle-color": "#168cff", "circle-stroke-color": "#fff", "circle-stroke-width": 2 } });
      if (!map.hasImage("navi-direction-arrow")) map.addImage("navi-direction-arrow", createDirectionImage(), { pixelRatio: 2 });
      map.addLayer({ id: "gps-direction", type: "symbol", source: "gps-point",
        filter: ["has", "heading"],
        layout: { "icon-image": "navi-direction-arrow", "icon-size": 0.72,
          "icon-rotate": ["get", "heading"], "icon-rotation-alignment": "map",
          "icon-pitch-alignment": "map", "icon-anchor": "center",
          "icon-allow-overlap": true, "icon-ignore-placement": true } });
    }
    const camera = { center: [lon, lat], duration: 450 };
    if (state.followHeading && headingIsReliable) {
      camera.bearing = window.NaviCamera.smoothBearing(map.getBearing(), heading, 0.32);
      camera.pitch = window.NaviCamera.pitchForMode(state.mode);
    }
    scheduleGpsMarkerRenderProbe();
    map.easeTo(camera);
  }"""

NEW_ADAPTER_SET_GPS = """  function setGps(lon, lat, heading = null, speedMps = null, options = {}) {
    if (!map || !ready) return;
    lastGpsPosition = { lon, lat };
    lastGpsSetAt = Date.now();
    lastMarkerOnScreen = null;
    lastMarkerRendered = null;
    const shouldCenter = !options || options.center !== false;
    const headingIsReliable = window.NaviCamera.isReliableHeading(heading, speedMps);
    const properties = headingIsReliable ? { heading: window.NaviCamera.normalizeBearing(heading) } : {};
    const data = { type: "Feature", geometry: { type: "Point", coordinates: [lon, lat] }, properties };
    if (map.getSource("gps-point")) map.getSource("gps-point").setData(data);
    else {
      map.addSource("gps-point", { type: "geojson", data });
      map.addLayer({ id: "gps-point", type: "circle", source: "gps-point",
        paint: { "circle-radius": 7, "circle-color": "#168cff", "circle-stroke-color": "#fff", "circle-stroke-width": 2 } });
      if (!map.hasImage("navi-direction-arrow")) map.addImage("navi-direction-arrow", createDirectionImage(), { pixelRatio: 2 });
      map.addLayer({ id: "gps-direction", type: "symbol", source: "gps-point",
        filter: ["has", "heading"],
        layout: { "icon-image": "navi-direction-arrow", "icon-size": 0.72,
          "icon-rotate": ["get", "heading"], "icon-rotation-alignment": "map",
          "icon-pitch-alignment": "map", "icon-anchor": "center",
          "icon-allow-overlap": true, "icon-ignore-placement": true } });
    }
    const camera = { duration: 450 };
    if (shouldCenter) camera.center = [lon, lat];
    if (state.followHeading && headingIsReliable) {
      camera.bearing = window.NaviCamera.smoothBearing(map.getBearing(), heading, 0.32);
      camera.pitch = window.NaviCamera.pitchForMode(state.mode);
    }
    scheduleGpsMarkerRenderProbe();
    if (shouldCenter || camera.bearing !== undefined || camera.pitch !== undefined) map.easeTo(camera);
  }

  function centerOnGps(options = {}) {
    if (!map || !ready || !lastGpsPosition) return false;
    const requestedZoom = Number.isFinite(options.zoom) ? options.zoom : 14;
    const targetZoom = Math.max(map.getZoom(), requestedZoom);
    map.easeTo({
      center: [lastGpsPosition.lon, lastGpsPosition.lat],
      zoom: targetZoom,
      duration: 450
    });
    return true;
  }

  function hasUserInteractedWithMap() {
    return userInteractedWithMap;
  }

  function resetUserInteraction() {
    userInteractedWithMap = false;
    return true;
  }"""

GPS_CONTROL_HELPERS = """  function updateGpsControls() {
    const stopButton = $("stopGpsBtn");
    const gpsStatus = $("gpsWatchStatus");
    const locateButton = $("locateBtn");
    if (stopButton) stopButton.disabled = !watching;
    if (gpsStatus) gpsStatus.textContent = watching ? "GPS測位中" : "GPS停止中";
    if (locateButton) locateButton.setAttribute("aria-label", "現在地へ移動");
  }

  function startGpsWatch() {
    if (watching) return true;
    gpsPermissionDenied = false;
    gpsFilter.reset();
    progressMonitor = NaviNavigation.createProgressMonitor();
    const safeModeMap = !graph.region && NaviMapLibre.isReady();
    safeModeFirstGpsFixPending = safeModeMap;
    if (safeModeMap) NaviMapLibre.resetUserInteraction();
    watching = NaviGPS.start(handleGpsPosition, error => {
      recordGpsDiagnosticError(error);
      if (Number(error && error.code) === 1) {
        gpsPermissionDenied = true;
        status("位置情報が許可されていません");
      } else {
        status("GPSエラー: " + (error && error.message ? error.message : "測位に失敗しました"));
      }
    });
    refreshGpsPermissionDiagnostic();
    updateGpsControls();
    if (watching) status("GPS測位を開始しました。位置情報の許可が必要です");
    else if (!gpsPermissionDenied) status("GPSを開始できませんでした");
    return watching;
  }

  function stopGpsWatch(announce = true) {
    NaviGPS.stop();
    watching = false;
    safeModeFirstGpsFixPending = false;
    gpsFilter.reset();
    progressMonitor = NaviNavigation.createProgressMonitor();
    updateGpsControls();
    if (announce) status("GPSを停止しました");
  }

  function locateCurrentPosition() {
    if (watching) {
      if (NaviMapLibre.isReady() && NaviMapLibre.centerOnGps({ zoom: 14 })) {
        status("現在地へ移動しました");
      } else {
        status(gpsPermissionDenied ? "位置情報が許可されていません" : "現在地を取得中です");
      }
      return;
    }
    startGpsWatch();
    if (!watching && gpsPermissionDenied) status("位置情報が許可されていません");
  }

"""

INDEX_GPS_CONTROLS = """    <section class="gps-settings">
      <h3>位置情報</h3>
      <p id="gpsWatchStatus" class="note" role="status">GPS停止中</p>
      <button id="stopGpsBtn" type="button" disabled>GPSを停止</button>
    </section>
    <hr class="settings-divider">"""

def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise ValueError(f"{label}: expected exactly one anchor, found {count}")
    return source.replace(old, new, 1)

def patch_adapter(source: str) -> str:
    if "let userInteractedWithMap = false;" not in source:
        source = replace_once(source,
            "let lastGpsPosition = null, lastGpsSetAt = null;",
            "let lastGpsPosition = null, lastGpsSetAt = null;\n  let userInteractedWithMap = false;",
            "adapter interaction state")
    if "userInteractedWithMap = false;\n    state.buildingsAvailable = false;" not in source:
        source = replace_once(source,
            "    ready = false;\n    state.buildingsAvailable = false;",
            "    ready = false;\n    userInteractedWithMap = false;\n    state.buildingsAvailable = false;",
            "reset interaction on map init")
    event_anchor = '    map.addControl(new maplibregl.NavigationControl({ visualizePitch: true, showCompass: true }), "bottom-right");'
    event_insert = """    if (typeof map.on === "function") {
      const markUserMapInteraction = event => {
        if (event && event.originalEvent) userInteractedWithMap = true;
      };
      for (const eventName of ["dragstart", "zoomstart", "rotatestart", "pitchstart"]) {
        map.on(eventName, markUserMapInteraction);
      }
    }
""" + event_anchor
    if "const markUserMapInteraction = event =>" not in source:
        source = replace_once(source, event_anchor, event_insert, "register user map gestures")
    source = replace_once(source, OLD_ADAPTER_SET_GPS, NEW_ADAPTER_SET_GPS, "setGps center option")
    source = replace_once(source,
        "zoomBy, resetNorth, isReady, getState, getGpsDiagnostics };",
        "zoomBy, resetNorth, isReady, getState, getGpsDiagnostics, centerOnGps,\n    hasUserInteractedWithMap, resetUserInteraction };",
        "export locate APIs")
    for required in ("function centerOnGps(options = {})", "function hasUserInteractedWithMap()",
                     "map.on(eventName, markUserMapInteraction)", "options.center !== false"):
        if required not in source:
            raise ValueError("adapter patch incomplete: " + required)
    return source

def patch_app(source: str) -> str:
    if "let safeModeFirstGpsFixPending = false, gpsPermissionDenied = false;" not in source:
        source = replace_once(source,
            "  let activeRoute=null,activeRouteGraph=null,simTimer=null,simIndex=0,voice=true,watching=false;",
            "  let activeRoute=null,activeRouteGraph=null,simTimer=null,simIndex=0,voice=true,watching=false;\n  let safeModeFirstGpsFixPending = false, gpsPermissionDenied = false;",
            "GPS locate state")
    if "function locateCurrentPosition()" not in source:
        source = replace_once(source, "  function handleGpsPosition(raw){",
            GPS_CONTROL_HELPERS + "  function handleGpsPosition(raw){",
            "insert GPS control helpers")
    old_safe_mode = """    } else if (NaviMapLibre.isReady()) {
      // Safe Mode can show the MapLibre basemap without loading the routing graph.
      // Send the live fix to the renderer that is actually visible.
      NaviMapLibre.setGps(p.lon, p.lat, p.heading, p.speed);
    } else {"""
    new_safe_mode = """    } else if (NaviMapLibre.isReady()) {
      // Safe Mode updates the marker continuously but only centers on the first fix.
      const shouldCenter = safeModeFirstGpsFixPending &&
        !NaviMapLibre.hasUserInteractedWithMap();
      NaviMapLibre.setGps(p.lon, p.lat, p.heading, p.speed, { center: shouldCenter });
      safeModeFirstGpsFixPending = false;
    } else {"""
    source = replace_once(source, old_safe_mode, new_safe_mode, "Safe Mode first-fix camera policy")
    old_stop = '$("stopBtn").addEventListener("click",()=>{stopDemo();NaviGPS.stop();watching=false;gpsFilter.reset();progressMonitor=NaviNavigation.createProgressMonitor();status("案内を停止しました")});'
    new_stop = '$("stopBtn").addEventListener("click",()=>{stopDemo();stopGpsWatch(false);status("案内を停止しました")});'
    source = replace_once(source, old_stop, new_stop, "preserve route stop behavior")
    old_locate = """  $("locateBtn").addEventListener("click",()=>{
    if(watching){NaviGPS.stop();watching=false;gpsFilter.reset();progressMonitor=NaviNavigation.createProgressMonitor();status("GPS停止");return}
    gpsFilter.reset();progressMonitor=NaviNavigation.createProgressMonitor();
    watching=NaviGPS.start(handleGpsPosition,e=>{recordGpsDiagnosticError(e);status("GPSエラー: "+e.message);});
    refreshGpsPermissionDiagnostic();
    if(watching)status("GPS測位を開始しました。位置情報の許可が必要です");
  });"""
    new_locate = """  $("locateBtn").setAttribute("aria-label", "現在地へ移動");
  $("locateBtn").addEventListener("click", locateCurrentPosition);
  $("stopGpsBtn").addEventListener("click", () => stopGpsWatch(true));
  updateGpsControls();"""
    source = replace_once(source, old_locate, new_locate, "replace locate button toggle")
    return source

def patch_index(source: str) -> str:
    if 'id="stopGpsBtn"' not in source:
        source = replace_once(source,
            '    <hr class="settings-divider">\n    <section class="data-manager">',
            INDEX_GPS_CONTROLS + '\n    <section class="data-manager">',
            "add settings GPS stop control")
    source = source.replace('id="locateBtn" aria-label="現在地・GPS"',
                            'id="locateBtn" aria-label="現在地へ移動"')
    if 'id="gpsWatchStatus"' not in source or 'id="locateBtn" aria-label="現在地へ移動"' not in source:
        raise ValueError("GPS control UI patch incomplete")
    return source

def write_atomic(path: Path, content: str) -> None:
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    fd, temp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(content)
        os.chmod(temp, mode)
        os.replace(temp, path)
    except Exception:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", required=True, type=Path)
    args = parser.parse_args()
    root = args.app_dir
    targets = {
        "js/maplibre-adapter.js": (patch_adapter, root / "js/maplibre-adapter.js"),
        "js/app.js": (patch_app, root / "js/app.js"),
        "index.html": (patch_index, root / "index.html"),
    }
    for label, (transform, path) in targets.items():
        if not path.is_file():
            raise SystemExit("Missing " + label)
        before = path.read_text(encoding="utf-8")
        try:
            after = transform(before)
        except ValueError as error:
            raise SystemExit(label + ": " + str(error)) from error
        if after != before:
            write_atomic(path, after)
    print("Applied Safe Mode first-fix GPS centering and locate controls")

if __name__ == "__main__":
    main()
