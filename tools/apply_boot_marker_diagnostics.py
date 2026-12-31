#!/usr/bin/env python3
"""Add privacy-safe boot-failure phase detail and truthful GPS-marker render diagnostics."""
from __future__ import annotations
import argparse
import os
import stat
import tempfile
from pathlib import Path

MARKER = "/* BOOT-MARKER-DIAGNOSTICS: 2027-01-01 */"

OLD_MARKER_REASON = '''  function markerFailureReason(snapshot) {
    const gps = snapshot.gps, map = snapshot.map;
    if (gps.callbacks === 0) return "no-callback";
    if (gps.branch === "legacy") return "branch-not-maplibre";
    if (!map.ready) return "map-not-ready";
    if (!map.gpsLayer) return "layer-missing";
    if (map.markerOnScreen === false) return "off-screen";
    if (map.markerRendered !== true) return "not-rendered";
    return "none";
  }'''
NEW_MARKER_REASON = '''  function markerFailureReason(snapshot) {
    const gps = snapshot.gps, map = snapshot.map;
    if (gps.callbacks === 0) return "no-callback";
    if (gps.branch === "legacy") return "branch-not-maplibre";
    if (!map.ready) return "map-not-ready";
    if (!map.gpsSource || !map.gpsLayer) return "layer-missing";
    if (map.markerOnScreen === false) return "off-screen";
    if (map.markerOnScreen === null || map.markerRendered === null) return "render-pending";
    if (map.markerRendered !== true) return "not-rendered";
    return "none";
  }

  function markerStatusLabel(snapshot) {
    const reason = markerFailureReason(snapshot);
    if (reason === "none") return "OK";
    if (reason === "no-callback") return "未測位";
    if (reason === "map-not-ready" || reason === "render-pending") return "確認待ち";
    if (reason === "branch-not-maplibre") return "対象外";
    if (reason === "off-screen") return "画面外";
    return "NG";
  }'''

def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise ValueError(f"{label}: expected one exact source anchor, found {count}")
    return source.replace(old, new, 1)

def patch_stage(source: str) -> str:
    if MARKER in source:
        required = (
            "failurePhase:", "failureCode:", "phaseAgeMs:",
            'function markerStatusLabel(snapshot)',
            '" · lastFailure=" + s.boot.failureCode',
            'markerStatusLabel(s)'
        )
        missing = [x for x in required if x not in source]
        if missing:
            raise ValueError("existing diagnostics patch is incomplete: " + ", ".join(missing))
        return source

    source = replace_once(
        source,
        '''      startupKind: ["normal", "safe", "retry"]
    })''',
        '''      startupKind: ["normal", "safe", "retry"],
      failurePhase: ["none", "fetch", "decompress", "parse", "convert", "poi", "addresses", "tiles", "unknown"],
      failureCode: ["none", "incomplete-at-phase", "asset-missing", "decompress-error", "parse-error",
        "convert-error", "poi-error", "addresses-error", "tiles-error", "storage-error", "aborted", "unknown"],
      phaseAgeMs: "nullableInt"
    })''',
        "extend boot diagnostic allow-list"
    )
    source = replace_once(
        source,
        'boot: { lastPhase: "none", failureCount: 0, startupKind: "normal" }',
        'boot: { lastPhase: "none", failureCount: 0, startupKind: "normal", failurePhase: "none", failureCode: "none", phaseAgeMs: null }',
        "extend boot diagnostic defaults"
    )
    source = replace_once(source, OLD_MARKER_REASON, NEW_MARKER_REASON, "distinguish pending marker probe")
    source = replace_once(
        source,
        '    const markerOk = s.map.gpsLayer === true && s.map.markerRendered === true;',
        '    const markerLabel = markerStatusLabel(s);',
        "use tri-state marker status"
    )
    source = replace_once(
        source,
        '"マーカー描画: " + (markerOk ? "OK" : "NG") + " · reason=" + markerFailureReason(s),',
        '"マーカー描画: " + markerLabel + " · reason=" + markerFailureReason(s),',
        "render truthful marker status"
    )
    source = replace_once(
        source,
        '''      "Boot: phase=" + s.boot.lastPhase + " · failures=" + s.boot.failureCount +
        " · startup=" + s.boot.startupKind''',
        '''      "Boot: phase=" + s.boot.lastPhase + " · failures=" + s.boot.failureCount +
        " · lastFailure=" + s.boot.failureCode + "@" + s.boot.failurePhase +
        " · phaseAgeMs=" + (s.boot.phaseAgeMs === null ? "unknown" : s.boot.phaseAgeMs) +
        " · startup=" + s.boot.startupKind''',
        "render safe boot failure summary"
    )
    source = replace_once(
        source,
        'probeSnapshot, refreshGpsDiagnostics, refreshBuildProbes, copyProbes });',
        'probeSnapshot, refreshGpsDiagnostics, refreshBuildProbes, copyProbes, markerFailureReason, markerStatusLabel });',
        "export read-only marker diagnostic helpers"
    )
    source = replace_once(source, "  function markerFailureReason(snapshot)", "  " + MARKER + "\\n  function markerFailureReason(snapshot)", "mark stage diagnostics")
    return source

def patch_adapter(source: str) -> str:
    if MARKER in source:
        required = (
            "const renderPosition = displayedGpsPosition || lastGpsPosition;",
            "map.project([renderPosition.lon, renderPosition.lat])",
            "lastMarkerOnScreen = null;",
            "lastMarkerRendered = null;"
        )
        missing = [x for x in required if x not in source]
        if missing:
            raise ValueError("existing adapter diagnostics patch is incomplete: " + ", ".join(missing))
        return source

    old_guard = '''    if (!map || !ready || !lastGpsPosition) {
      lastMarkerOnScreen = false;
      lastMarkerRendered = false;
      return;
    }
    try {
      const point = map.project([lastGpsPosition.lon, lastGpsPosition.lat]);'''
    new_guard = '''    if (!map || !ready || !lastGpsPosition) {
      // No completed probe yet is not proof that the marker failed to render.
      lastMarkerOnScreen = null;
      lastMarkerRendered = null;
      return;
    }
    try {
      // During PR #97 marker interpolation, inspect the coordinate currently drawn,
      // not the next authoritative GPS target that has not reached the screen yet.
      const renderPosition = displayedGpsPosition || lastGpsPosition;
      const point = map.project([renderPosition.lon, renderPosition.lat]);'''
    source = replace_once(source, old_guard, new_guard, "probe the displayed interpolated marker")
    if "const renderPosition = displayedGpsPosition || lastGpsPosition;" not in source:
        raise ValueError("displayed marker position is not used by render diagnostics")
    source = replace_once(source, "  function updateGpsMarkerRender()", "  " + MARKER + "\\n  function updateGpsMarkerRender()", "mark adapter diagnostics")
    return source

def patch_app(source: str) -> str:
    if MARKER in source:
        required = (
            "function graphBootFailureCode(error, phase)",
            'graphBootAttempt.phaseStartedAt = Date.now();',
            'failureCode: "none"',
            'phaseStartedAt: startedAt',
            'options.failureCode'
        )
        missing = [x for x in required if x not in source]
        if missing:
            raise ValueError("existing boot diagnostics patch is incomplete: " + ", ".join(missing))
        return source

    old_refresh = '''      const rawCount = Number(localStorage.getItem("iphone-navi:graph-boot-failures:v1"));
      if (typeof stageDiagnostics.setProbe === "function") {
        stageDiagnostics.setProbe("boot", "lastPhase", phase);
        stageDiagnostics.setProbe("boot", "failureCount",
          Number.isSafeInteger(rawCount) && rawCount >= 0 ? rawCount : 0);
        stageDiagnostics.setProbe("boot", "startupKind", startupKind);
      }'''
    new_refresh = '''      const rawCount = Number(localStorage.getItem("iphone-navi:graph-boot-failures:v1"));
      const failurePhases = ["none", "fetch", "decompress", "parse", "convert", "poi", "addresses", "tiles", "unknown"];
      const failureCodes = ["none", "incomplete-at-phase", "asset-missing", "decompress-error", "parse-error",
        "convert-error", "poi-error", "addresses-error", "tiles-error", "storage-error", "aborted", "unknown"];
      const failurePhase = marker && failurePhases.includes(marker.failurePhase)
        ? marker.failurePhase : (marker && phase !== "complete"
          ? (failurePhases.includes(phase) ? phase : "unknown") : "none");
      const failureCode = marker && failureCodes.includes(marker.failureCode)
        ? marker.failureCode : (marker && phase !== "complete" ? "incomplete-at-phase" : "none");
      const phaseStartedAt = marker && Number.isSafeInteger(marker.phaseStartedAt) ? marker.phaseStartedAt : null;
      const phaseAgeMs = phaseStartedAt === null ? null :
        Math.min(2147483647, Math.max(0, Date.now() - phaseStartedAt));
      if (typeof stageDiagnostics.setProbe === "function") {
        stageDiagnostics.setProbe("boot", "lastPhase", phase);
        stageDiagnostics.setProbe("boot", "failureCount",
          Number.isSafeInteger(rawCount) && rawCount >= 0 ? rawCount : 0);
        stageDiagnostics.setProbe("boot", "startupKind", startupKind);
        stageDiagnostics.setProbe("boot", "failurePhase", failurePhase);
        stageDiagnostics.setProbe("boot", "failureCode", failureCode);
        stageDiagnostics.setProbe("boot", "phaseAgeMs", phaseAgeMs);
      }'''
    source = replace_once(source, old_refresh, new_refresh, "publish safe boot failure probes")

    old_record = '''  function recordGraphBootFailure(marker) {
    if (!marker || marker.interruptedByUser === true) return readGraphBootFailureCount();
    if (marker.failureCountRecorded === true) return readGraphBootFailureCount();
    const current = readGraphBootFailureCount();'''
    new_record = '''  function recordGraphBootFailure(marker) {
    if (!marker || marker.interruptedByUser === true) return readGraphBootFailureCount();
    if (!marker.failureCode || marker.failureCode === "none") {
      marker.failureCode = marker.failed === true ? "unknown" : "incomplete-at-phase";
    }
    if (!marker.failurePhase) {
      marker.failurePhase = typeof marker.phase === "string" ? marker.phase : "unknown";
    }
    if (marker.failureCountRecorded === true) return readGraphBootFailureCount();
    const current = readGraphBootFailureCount();'''
    source = replace_once(source, old_record, new_record, "record incomplete boot marker reason")

    source = replace_once(
        source,
        '''      phase: "fetch",
      startedAt,
      attemptedAt: startedAt,''',
        '''      phase: "fetch",
      phaseStartedAt: startedAt,
      failureCode: "none",
      failurePhase: "none",
      startedAt,
      attemptedAt: startedAt,''',
        "initialize boot phase timing and failure metadata"
    )
    source = replace_once(
        source,
        '''    graphBootAttempt.phase = phase;
    refreshBootProbe(graphBootSafeMode ? "safe" : "normal");''',
        '''    graphBootAttempt.phase = phase;
    graphBootAttempt.phaseStartedAt = Date.now();
    refreshBootProbe(graphBootSafeMode ? "safe" : "normal");''',
        "record phase start time"
    )

    code_helper = '''  function graphBootFailureCode(error, phase) {
    const name = error && typeof error.name === "string" ? error.name : "";
    if (name === "AbortError") return "aborted";
    if (name === "QuotaExceededError" || name === "SecurityError") return "storage-error";
    switch (phase) {
      case "fetch": return "asset-missing";
      case "decompress": return "decompress-error";
      case "parse": return "parse-error";
      case "convert": return "convert-error";
      case "poi": return "poi-error";
      case "addresses": return "addresses-error";
      case "tiles": return "tiles-error";
      default: return "unknown";
    }
  }

'''
    source = replace_once(source, '  function showGraphBootSafeMode(message, options = {}) {', code_helper + '  function showGraphBootSafeMode(message, options = {}) {',
                         "add fixed-code boot failure classifier")
    source = replace_once(
        source,
        '''  function showGraphBootSafeMode(message, options = {}) {
    graphBootSafeMode = true;
    recordGraphBootFailure(graphBootAttempt);''',
        '''  function showGraphBootSafeMode(message, options = {}) {
    graphBootSafeMode = true;
    if (graphBootAttempt) {
      const allowedFailureCodes = ["asset-missing", "decompress-error", "parse-error", "convert-error",
        "poi-error", "addresses-error", "tiles-error", "storage-error", "aborted", "unknown"];
      if (options && allowedFailureCodes.includes(options.failureCode)) {
        graphBootAttempt.failureCode = options.failureCode;
      } else if (!graphBootAttempt.failureCode || graphBootAttempt.failureCode === "none") {
        graphBootAttempt.failureCode = "incomplete-at-phase";
      }
      graphBootAttempt.failurePhase = typeof graphBootAttempt.phase === "string" ? graphBootAttempt.phase : "unknown";
    }
    recordGraphBootFailure(graphBootAttempt);''',
        "record safe failure code before persisting Safe Mode"
    )

    # Catch paths keep the user-facing message unchanged; only a fixed error class is persisted.
    source = replace_once(
        source,
        '''      if (readGraphBootAttempt()) showGraphBootSafeMode("道路データ読み込みに失敗しました。自動再試行を停止しました: " + e.message);''',
        '''      if (readGraphBootAttempt()) showGraphBootSafeMode(
        "道路データ読み込みに失敗しました。自動再試行を停止しました: " + e.message,
        { failureCode: graphBootFailureCode(e, graphBootAttempt && graphBootAttempt.phase) }
      );''',
        "classify download-triggered graph boot failure"
    )
    source = replace_once(
        source,
        '''      showGraphBootSafeMode("道路データの再読み込みに失敗しました。Safe Modeを維持します: " + error.message);''',
        '''      showGraphBootSafeMode(
        "道路データの再読み込みに失敗しました。Safe Modeを維持します: " + error.message,
        { failureCode: graphBootFailureCode(error, graphBootAttempt && graphBootAttempt.phase) }
      );''',
        "classify manual retry failure"
    )
    source = replace_once(
        source,
        '''        showGraphBootSafeMode("保存データの読み込みに失敗しました。自動再試行を停止しました: " + error.message);''',
        '''        showGraphBootSafeMode(
          "保存データの読み込みに失敗しました。自動再試行を停止しました: " + error.message,
          { failureCode: graphBootFailureCode(error, graphBootAttempt && graphBootAttempt.phase) }
        );''',
        "classify automatic restore failure"
    )
    required = (
        "function graphBootFailureCode(error, phase)",
        "phaseStartedAt: startedAt",
        "failureCode: \"none\"",
        'stageDiagnostics.setProbe("boot", "failureCode", failureCode);',
        'options.failureCode'
    )
    missing = [x for x in required if x not in source]
    if missing:
        raise ValueError("boot failure diagnostics patch incomplete: " + ", ".join(missing))
    source = replace_once(source, "  function graphBootFailureCode(error, phase)", "  " + MARKER + "\\n  function graphBootFailureCode(error, phase)", "mark app boot diagnostics")
    return source

def write_atomic(path: Path, content: str) -> None:
    mode = stat.S_IMODE(path.stat().st_mode)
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

def patch_dir(root: Path) -> bool:
    transforms = {
        root / "js/app.js": patch_app,
        root / "js/maplibre-adapter.js": patch_adapter,
        root / "js/stage-diagnostics.js": patch_stage,
    }
    updated = {}
    for path, transform in transforms.items():
        if not path.is_file():
            raise FileNotFoundError(str(path))
        before = path.read_text(encoding="utf-8")
        updated[path] = (before, transform(before))
    for path, (before, after) in updated.items():
        if before != after:
            write_atomic(path, after)
    return any(before != after for before, after in updated.values())

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    root = parser.parse_args().app_dir
    print("Boot and marker diagnostics " + ("applied" if patch_dir(root) else "already applied"))

if __name__ == "__main__":
    main()
