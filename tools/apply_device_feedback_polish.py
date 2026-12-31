#!/usr/bin/env python3
from __future__ import annotations
import argparse, os, stat, tempfile
from pathlib import Path

MARKER = "/* DEVICE-FEEDBACK-POLISH: 2027-01-01 */"
GPS_BLOCK = """  function gpsMarkerFeature(p, heading) {
    return { type: "Feature", geometry: { type: "Point", coordinates: [p.lon, p.lat] },
      properties: Number.isFinite(heading) ? { heading } : {} };
  }
  function animateGpsMarker(start, target, targetHeading, duration) {
    const src = map && map.getSource("gps-point");
    if (!src) return false;
    if (markerAnimationFrame !== null && typeof window.cancelAnimationFrame === "function") window.cancelAnimationFrame(markerAnimationFrame);
    markerAnimationFrame = null;
    const token = ++markerAnimationToken;
    const from = displayedGpsPosition || start || target;
    const fromHeading = displayedGpsHeading;
    if (typeof window.requestAnimationFrame !== "function" || duration <= 0 || !from) {
      src.setData(gpsMarkerFeature(target, targetHeading));
      displayedGpsPosition = { ...target };
      displayedGpsHeading = Number.isFinite(targetHeading) ? targetHeading : null;
      return false;
    }
    const startAt = Date.now();
    let lastPaintAt = -Infinity;
    const lonDelta = ((target.lon - from.lon + 540) % 360) - 180;
    const tick = () => {
      if (token !== markerAnimationToken || !map || !ready) return;
      const now = Date.now();
      const t = Math.min(1, Math.max(0, (now - startAt) / duration));
      const eased = t * t * (3 - 2 * t);
      const p = { lon: from.lon + lonDelta * eased, lat: from.lat + (target.lat - from.lat) * eased };
      let h = null;
      if (Number.isFinite(targetHeading)) {
        const base = Number.isFinite(fromHeading) ? fromHeading : targetHeading;
        h = window.NaviCamera.normalizeBearing(base + window.NaviCamera.shortestBearingDelta(base, targetHeading) * eased);
      }
      if (now - lastPaintAt >= 33 || t >= 1) {
        src.setData(gpsMarkerFeature(p, h));
        displayedGpsPosition = p;
        displayedGpsHeading = h;
        lastPaintAt = now;
      }
      if (t < 1) markerAnimationFrame = window.requestAnimationFrame(tick);
      else {
        markerAnimationFrame = null;
        displayedGpsPosition = { ...target };
        displayedGpsHeading = Number.isFinite(targetHeading) ? targetHeading : null;
        scheduleGpsMarkerRenderProbe();
      }
    };
    markerAnimationFrame = window.requestAnimationFrame(tick);
    return true;
  }

  function setGps(lon, lat, heading = null, speedMps = null, options = {}) {
    if (!map || !ready) return;
    const previous = displayedGpsPosition || lastGpsPosition;
    const previousAt = lastGpsSetAt;
    const now = Date.now();
    const target = { lon, lat };
    lastGpsPosition = target;
    lastGpsSetAt = now;
    lastMarkerOnScreen = null;
    lastMarkerRendered = null;
    const shouldCenter = !options || options.center !== false;
    const reliable = window.NaviCamera.isReliableHeading(heading, speedMps);
    const targetHeading = reliable ? window.NaviCamera.normalizeBearing(heading) : null;
    const src = map.getSource("gps-point");
    let duration = 0;
    if (!src) {
      const data = gpsMarkerFeature(target, targetHeading);
      map.addSource("gps-point", { type: "geojson", data });
      map.addLayer({ id: "gps-point", type: "circle", source: "gps-point",
        paint: { "circle-radius": 7, "circle-color": "#168cff", "circle-stroke-color": "#fff", "circle-stroke-width": 2 } });
      if (!map.hasImage("navi-direction-arrow")) map.addImage("navi-direction-arrow", createDirectionImage(), { pixelRatio: 2 });
      map.addLayer({ id: "gps-direction", type: "symbol", source: "gps-point", filter: ["has", "heading"],
        layout: { "icon-image": "navi-direction-arrow", "icon-size": 0.72, "icon-rotate": ["get", "heading"],
          "icon-rotation-alignment": "map", "icon-pitch-alignment": "map", "icon-anchor": "center",
          "icon-allow-overlap": true, "icon-ignore-placement": true } });
      displayedGpsPosition = { ...target };
      displayedGpsHeading = targetHeading;
      scheduleGpsMarkerRenderProbe();
    } else {
      if (previous && Number.isFinite(previousAt)) {
        const dx = (target.lon - previous.lon) * 111320 * Math.max(0.05, Math.cos(target.lat * Math.PI / 180));
        const dy = (target.lat - previous.lat) * 110574;
        const meters = Math.hypot(dx, dy);
        const interval = now - previousAt;
        if (meters >= 0.6 && meters <= 120 && interval > 0 && interval <= 5000) duration = Math.max(160, Math.min(450, interval));
      }
      animateGpsMarker(previous, target, targetHeading, duration);
      if (duration <= 0) scheduleGpsMarkerRenderProbe();
    }
    const camera = { duration: duration || 280 };
    if (shouldCenter) camera.center = [lon, lat];
    if (state.followHeading && reliable) {
      camera.bearing = window.NaviCamera.smoothBearing(map.getBearing(), heading, 0.32);
      // Preserve the manually selected pitch; GPS updates never set camera.pitch.
    }
    if (shouldCenter || camera.bearing !== undefined) map.easeTo(camera);
  }

"""
NOTICE = """    <section class="data-manager safe-mode-notice" id="graphBootSafeNotice" hidden>
      <details class="safe-mode-details">
        <summary>道路データ Safe Mode · 詳細</summary>
        <p class="note" id="graphBootSafeMessage" role="status">前回の道路データ読み込みが完了していません。地図のみ表示しています。</p>
      </details>
      <button id="retryGraphBoot" class="primary" type="button" hidden>道路データを再試行</button>
    </section>
"""
CSS = """
/* DEVICE-FEEDBACK-POLISH: 2027-01-01 */
.topbar { position: relative; }
.safe-mode-notice { position:absolute; z-index:20; top:7px; left:10px; right:64px; max-width:none; margin:0; padding:0; }
.safe-mode-notice[hidden] { display:none; }
.safe-mode-details { position:relative; color:#dce6ed; font-size:11px; }
.safe-mode-details summary { cursor:pointer; min-height:34px; display:flex; align-items:center; overflow:hidden; white-space:nowrap; text-overflow:ellipsis; padding:6px 112px 6px 9px; border:1px solid #587080; border-radius:10px; background:#142b3a; color:#edf5fa; box-shadow:0 3px 12px #0007; list-style:revert; }
.safe-mode-notice > #retryGraphBoot { position:absolute; top:3px; right:4px; width:auto; max-width:104px; min-height:28px; margin:0; padding:4px 7px; font-size:10px; line-height:1.2; white-space:nowrap; }
.safe-mode-details #graphBootSafeMessage { position:absolute; top:calc(100% + 5px); left:0; right:0; z-index:21; max-height:32dvh; overflow:auto; margin:0; padding:9px 10px; border:1px solid #587080; border-radius:10px; background:#142b3a; color:#dce6ed; box-shadow:0 4px 16px #0009; line-height:1.45; }
.safe-mode-details:not([open]) #graphBootSafeMessage { display:none; }
@media (max-width:380px) { .safe-mode-notice { left:7px; right:60px; } .safe-mode-details summary { padding-right:100px; font-size:10px; } .safe-mode-notice > #retryGraphBoot { max-width:94px; font-size:9px; padding-inline:5px; } }
"""

def replace_once(s, old, new, label):
    if s.count(old) != 1: raise ValueError(f"{label}: expected one exact match, got {s.count(old)}")
    return s.replace(old, new, 1)

def patch_adapter(s):
    if "function animateGpsMarker(start, target, targetHeading, duration)" in s:
        block = s[s.index("  function setGps("):s.index("  function centerOnGps(")]
        if "camera.pitch =" in block: raise ValueError("GPS camera path still overwrites pitch")
        return s
    s = replace_once(s, "  let lastGpsPosition = null, lastGpsSetAt = null;",
        "  let lastGpsPosition = null, lastGpsSetAt = null;\n  let displayedGpsPosition = null, displayedGpsHeading = null;\n  let markerAnimationFrame = null, markerAnimationToken = 0;", "GPS display state")
    reset = "    lastGpsPosition = null;\n    lastGpsSetAt = null;"
    reset_new = """    if (markerAnimationFrame !== null && typeof window.cancelAnimationFrame === "function") window.cancelAnimationFrame(markerAnimationFrame);
    markerAnimationFrame = null;
    markerAnimationToken++;
    lastGpsPosition = null;
    lastGpsSetAt = null;
    displayedGpsPosition = null;
    displayedGpsHeading = null;"""
    s = replace_once(s, reset, reset_new, "map init animation reset")
    a, b = s.index("  function setGps("), s.index("  function centerOnGps(", s.index("  function setGps("))
    return s[:a] + GPS_BLOCK + s[b:]

def patch_html(s):
    ident = 'id="graphBootSafeNotice"'
    if s.count(ident) == 1 and s.index(ident) < s.index('id="settingsBtn"'):
        if s.index(ident) > s.index('class="bottom-panel"'): raise ValueError("notice remains in bottom panel")
        if "<summary>道路データ Safe Mode · 詳細</summary>" not in s: raise ValueError("notice summary incomplete")
        return s
    start = s.index('      <section class="data-manager safe-mode-notice" id="graphBootSafeNotice" hidden>')
    end = s.index("      </section>\n", start) + len("      </section>\n")
    s = s[:start] + s[end:]
    anchor = '    <button id="settingsBtn" aria-label="設定">⚙</button>'
    return replace_once(s, anchor, NOTICE + anchor, "topbar settings")

def patch_css(s):
    if MARKER in s:
        for token in ("right:64px", "top:calc(100% + 5px)", "max-height:32dvh", ".safe-mode-notice[hidden]"):
            if token not in s: raise ValueError("incomplete Safe Mode overlay CSS: " + token)
        return s
    return s.rstrip() + "\n" + MARKER + CSS

def write_atomic(path, value):
    mode = stat.S_IMODE(path.stat().st_mode)
    fd, temp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f: f.write(value)
        os.chmod(temp, mode)
        os.replace(temp, path)
    except Exception:
        try: os.unlink(temp)
        except OSError: pass
        raise

def patch_dir(root):
    transforms = {"js/maplibre-adapter.js":patch_adapter, "index.html":patch_html, "css/navi.css":patch_css}
    changes = {}
    for name, fn in transforms.items():
        path = root / name
        before = path.read_text(encoding="utf-8")
        changes[path] = (before, fn(before))
    for path, (before, after) in changes.items():
        if before != after: write_atomic(path, after)
    return any(a != b for a, b in changes.values())

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    root = parser.parse_args().app_dir
    print("Device feedback polish " + ("applied" if patch_dir(root) else "already applied"))
