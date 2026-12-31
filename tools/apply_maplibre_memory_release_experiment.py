#!/usr/bin/env python3
"""Apply the opt-in E7 MapLibre release-before-decompress experiment."""
from __future__ import annotations
import argparse
from pathlib import Path

ADAPTER_API_ANCHOR = "  function isReady() { return ready; }"
APP_MARKER_ANCHOR = "  let graphBootSafeMode = false;"
PHASE_ANCHOR = '''    graphBootAttempt.phase = phase;
    graphBootAttempt.phaseStartedAt = Date.now();
    refreshBootProbe(graphBootSafeMode ? "safe" : "normal");'''
RETRY_ANCHOR = '''      await loadOfflineRegion("chiba");
      $("turnInstruction").textContent = "目的地を入力してください";
      status("千葉県の保存済みオフラインデータを再読み込みしました");'''
RETRY_START_ANCHOR = '''      if (inspection.status !== "complete") {
        throw new Error("千葉県のオフラインデータが見つかりません。先に地域データをダウンロードしてください");
      }
      await loadOfflineRegion("chiba");'''

def patch_adapter(source: str) -> str:
    function = '''  async function releaseForMemoryTest() {
    if (initPromise) {
      try { await initPromise; } catch (_) {}
    }
    if (!map || !ready || !protocol) return { released: false, reason: "not-ready" };
    if (!window.maplibregl || typeof window.maplibregl.removeProtocol !== "function") {
      return { released: false, reason: "protocol-unregister-unavailable" };
    }

    if (pendingGpsIdleHandler && typeof map.off === "function") {
      try { map.off("idle", pendingGpsIdleHandler); } catch (_) {}
    }
    pendingGpsIdleHandler = null;
    if (markerAnimationFrame !== null && typeof window.cancelAnimationFrame === "function") {
      window.cancelAnimationFrame(markerAnimationFrame);
    }
    markerAnimationFrame = null;
    markerAnimationToken++;

    const oldMap = map;
    try {
      oldMap.remove();
    } catch (_) {
      return { released: false, reason: "map-remove-failed" };
    }
    map = null;
    ready = false;
    activeInitKey = null;
    activeInitResult = null;
    lastGpsPosition = null;
    lastGpsSetAt = null;
    displayedGpsPosition = null;
    displayedGpsHeading = null;
    lastMarkerOnScreen = null;
    lastMarkerRendered = null;
    gpsFollowEnabled = false;
    userInteractedWithMap = false;
    state.buildingsAvailable = false;

    try {
      window.maplibregl.removeProtocol("pmtiles");
    } catch (_) {
      // Keep the still-registered Protocol object for a Safe Mode map-only retry.
      return { released: false, reason: "protocol-unregister-failed" };
    }
    // Dropping the Protocol releases its PMTiles archive map and associated references.
    protocol = null;
    return { released: true, reason: "released", protocolUnregistered: true };
  }

'''
    if "async function releaseForMemoryTest()" not in source:
        if source.count(ADAPTER_API_ANCHOR) != 1:
            raise ValueError("MapLibre adapter API insertion anchor is missing or ambiguous")
        source = source.replace(ADAPTER_API_ANCHOR, function + ADAPTER_API_ANCHOR, 1)
        source = source.replace(
            "    zoomBy, resetNorth, isReady, getState, getGpsDiagnostics, centerOnGps,",
            "    zoomBy, resetNorth, releaseForMemoryTest, isReady, getState, getGpsDiagnostics, centerOnGps,",
            1,
        )
    required = ("async function releaseForMemoryTest()", 'window.maplibregl.removeProtocol("pmtiles")',
                "protocol = null;", "releaseForMemoryTest, isReady")
    missing = [item for item in required if item not in source]
    if missing:
        raise ValueError("MapLibre memory-release API is incomplete: " + ", ".join(missing))
    return source

def patch_lab(source: str) -> str:
    anchor = '  document.getElementById("copyResult").addEventListener("click", async () => {'
    helper = """  function readMapReleaseExperimentForDiagnostics() {
    const key = "iphone-navi:map-release-experiment:v1";
    const modes = ["map-active", "map-released"];
    const phases = ["retry", "fetch", "decompress", "parse", "convert", "poi", "addresses", "tiles"];
    const reasons = ["not-ready", "protocol-unregister-unavailable", "map-remove-failed",
      "protocol-unregister-failed", "released", "unknown"];
    const outcomes = ["in-progress", "success", "failed"];
    const integer = value => Number.isSafeInteger(value) && value >= 0 ? value : null;
    try {
      const raw = localStorage.getItem(key);
      if (!raw) return null;
      const record = JSON.parse(raw);
      if (!record || record.schemaVersion !== 1 || !modes.includes(record.mode)) return null;
      return {
        schemaVersion: 1,
        mode: record.mode,
        buildId: typeof record.buildId === "string" && record.buildId.length <= 64 ? record.buildId : "unknown",
        startedAt: integer(record.startedAt),
        phase: phases.includes(record.phase) ? record.phase : "unknown",
        phaseStartedAt: integer(record.phaseStartedAt),
        mapWasReady: typeof record.mapWasReady === "boolean" ? record.mapWasReady : null,
        releaseAttempted: record.releaseAttempted === true,
        releaseSucceeded: record.releaseSucceeded === true,
        releaseReason: reasons.includes(record.releaseReason) ? record.releaseReason : null,
        releaseDurationMs: integer(record.releaseDurationMs),
        decompressStartedAt: integer(record.decompressStartedAt),
        decompressCompletedAt: integer(record.decompressCompletedAt),
        decompressDurationMs: integer(record.decompressDurationMs),
        outcome: outcomes.includes(record.outcome) ? record.outcome : "in-progress",
        failedAt: integer(record.failedAt),
        failedPhase: phases.includes(record.failedPhase) ? record.failedPhase : null,
        finishedAt: integer(record.finishedAt),
        mapReadyAfter: typeof record.mapReadyAfter === "boolean" ? record.mapReadyAfter : null
      };
    } catch (_) {
      return null;
    }
  }

"""
    if "function readMapReleaseExperimentForDiagnostics()" not in source:
        if source.count(anchor) != 1:
            raise ValueError("lab diagnostics-copy anchor is missing or ambiguous")
        source = source.replace(anchor, helper + anchor, 1)
    old = "navigator.clipboard.writeText(JSON.stringify({ current: resultNode.textContent, results: readResults(), checkpoint: readPreviousCheckpoint() }, null, 2))"
    new = """navigator.clipboard.writeText(JSON.stringify({
      current: resultNode.textContent,
      results: readResults(),
      checkpoint: readPreviousCheckpoint(),
      mapReleaseExperiment: readMapReleaseExperimentForDiagnostics()
    }, null, 2))"""
    if old in source:
        if source.count(old) != 1:
            raise ValueError("lab diagnostics-copy payload is ambiguous")
        source = source.replace(old, new, 1)
    if "mapReleaseExperiment: readMapReleaseExperimentForDiagnostics()" not in source:
        raise ValueError("lab diagnostics-copy payload is incomplete")
    export_old = "    loadExpectedRoutingMetadata, readStreamingConvert\n  });"
    export_new = "    loadExpectedRoutingMetadata, readStreamingConvert, readMapReleaseExperimentForDiagnostics\n  });"
    if export_old in source:
        if source.count(export_old) != 1:
            raise ValueError("lab E7 diagnostics export is ambiguous")
        source = source.replace(export_old, export_new, 1)
    if "readMapReleaseExperimentForDiagnostics\n  });" not in source:
        raise ValueError("lab E7 diagnostics API export is incomplete")
    return source

def patch_app(source: str) -> str:
    block = '''  const MAP_RELEASE_EXPERIMENT_KEY = "iphone-navi:map-release-experiment:v1";
  const MAP_RELEASE_EXPERIMENT_ENABLED =
    new URLSearchParams(window.location.search).get("naviDecompressMapRelease") === "1";
  let mapReleaseExperiment = null;
  let mapReleaseExperimentActive = false;

  function persistMapReleaseExperiment(changes) {
    if (!mapReleaseExperiment) return false;
    Object.assign(mapReleaseExperiment, changes || {});
    try {
      localStorage.setItem(MAP_RELEASE_EXPERIMENT_KEY, JSON.stringify(mapReleaseExperiment));
      return true;
    } catch (_) {
      return false;
    }
  }

  function beginMapReleaseExperiment() {
    const now = Date.now();
    mapReleaseExperiment = {
      schemaVersion: 1,
      mode: MAP_RELEASE_EXPERIMENT_ENABLED ? "map-released" : "map-active",
      buildId: document.documentElement?.dataset?.buildId || "unknown",
      startedAt: now,
      phase: "retry",
      phaseStartedAt: now,
      mapWasReady: NaviMapLibre.isReady() === true,
      releaseAttempted: false,
      releaseSucceeded: false,
      outcome: "in-progress"
    };
    mapReleaseExperimentActive = true;
    persistMapReleaseExperiment({});
  }

'''
    if "const MAP_RELEASE_EXPERIMENT_KEY" not in source:
        if source.count(APP_MARKER_ANCHOR) != 1:
            raise ValueError("app boot marker insertion anchor is missing or ambiguous")
        source = source.replace(APP_MARKER_ANCHOR, APP_MARKER_ANCHOR + "\n" + block.rstrip(), 1)

    phase_update = '''    if (mapReleaseExperimentActive && mapReleaseExperiment) {
      const now = Date.now();
      const changes = { phase, phaseStartedAt: now };
      if (phase === "decompress") changes.decompressStartedAt = now;
      if (phase === "parse" && Number.isSafeInteger(mapReleaseExperiment.decompressStartedAt) &&
          !Number.isSafeInteger(mapReleaseExperiment.decompressCompletedAt)) {
        changes.decompressCompletedAt = now;
      }
      persistMapReleaseExperiment(changes);
    }
'''
    if "changes.decompressStartedAt = now" not in source:
        if source.count(PHASE_ANCHOR) != 1:
            raise ValueError("setGraphBootPhase insertion anchor is missing or ambiguous")
        source = source.replace(PHASE_ANCHOR, PHASE_ANCHOR + "\n" + phase_update.rstrip(), 1)

    retry_start = '''      beginMapReleaseExperiment();
      if (MAP_RELEASE_EXPERIMENT_ENABLED) {
        const releaseStartedAt = Date.now();
        persistMapReleaseExperiment({ releaseAttempted: true, releaseStartedAt });
        const releaseResult = await NaviMapLibre.releaseForMemoryTest();
        const releaseFinishedAt = Date.now();
        persistMapReleaseExperiment({
          releaseSucceeded: !!(releaseResult && releaseResult.released === true),
          releaseReason: releaseResult && ["not-ready", "protocol-unregister-unavailable",
            "map-remove-failed", "protocol-unregister-failed", "released"].includes(releaseResult.reason)
            ? releaseResult.reason : "unknown",
          releaseFinishedAt,
          releaseDurationMs: Math.max(0, Math.min(2147483647, releaseFinishedAt - releaseStartedAt))
        });
        if (!releaseResult || releaseResult.released !== true) {
          throw new Error("E7比較を中止しました。MapLibreを安全に解放できませんでした");
        }
        $("mapLibre").hidden = true;
        $("mapCanvas").style.visibility = "visible";
      }
'''
    if "beginMapReleaseExperiment();" not in source:
        if source.count(RETRY_START_ANCHOR) != 1:
            raise ValueError("manual retry insertion anchor is missing or ambiguous")
        source = source.replace(RETRY_START_ANCHOR,
            RETRY_START_ANCHOR.replace('      await loadOfflineRegion("chiba");', retry_start + '      await loadOfflineRegion("chiba");'), 1)

    retry_success = '''      $("turnInstruction").textContent = "目的地を入力してください";
      const finishedAt = Date.now();
      persistMapReleaseExperiment({
        outcome: "success",
        finishedAt,
        decompressDurationMs: Number.isSafeInteger(mapReleaseExperiment.decompressStartedAt) &&
          Number.isSafeInteger(mapReleaseExperiment.decompressCompletedAt)
          ? Math.max(0, Math.min(2147483647,
              mapReleaseExperiment.decompressCompletedAt - mapReleaseExperiment.decompressStartedAt)) : null,
        mapReadyAfter: NaviMapLibre.isReady() === true
      });
      mapReleaseExperimentActive = false;
      status("千葉県の保存済みオフラインデータを再読み込みしました");
'''
    if 'outcome: "success"' not in source:
        if source.count(RETRY_ANCHOR) != 1:
            raise ValueError("manual retry success anchor is missing or ambiguous")
        source = source.replace(RETRY_ANCHOR, retry_success, 1)

    catch_anchor = '''    } catch (error) {
      console.warn("Manual offline region retry failed", error);'''
    catch_update = '''    } catch (error) {
      if (mapReleaseExperimentActive && mapReleaseExperiment) {
        persistMapReleaseExperiment({
          outcome: "failed",
          failedAt: Date.now(),
          failedPhase: graphBootAttempt && typeof graphBootAttempt.phase === "string"
            ? graphBootAttempt.phase : "retry"
        });
        mapReleaseExperimentActive = false;
      }
      console.warn("Manual offline region retry failed", error);'''
    if 'failedPhase: graphBootAttempt' not in source:
        if source.count(catch_anchor) != 1:
            raise ValueError("manual retry catch anchor is missing or ambiguous")
        source = source.replace(catch_anchor, catch_update, 1)

    required = ("naviDecompressMapRelease", "beginMapReleaseExperiment();",
                'outcome: "success"', 'outcome: "failed"',
                "changes.decompressStartedAt = now", "decompressCompletedAt")
    missing = [item for item in required if item not in source]
    if missing:
        raise ValueError("app E7 experiment instrumentation is incomplete: " + ", ".join(missing))
    return source

def apply(app_dir: Path) -> None:
    adapter_path = app_dir / "js" / "maplibre-adapter.js"
    app_path = app_dir / "js" / "app.js"
    lab_path = app_dir / "decompress-memory-lab.html"
    if not adapter_path.is_file() or not app_path.is_file() or not lab_path.is_file():
        raise FileNotFoundError("candidate app must contain app.js, maplibre-adapter.js, and decompress-memory-lab.html")
    adapter = adapter_path.read_text(encoding="utf-8")
    app = app_path.read_text(encoding="utf-8")
    lab = lab_path.read_text(encoding="utf-8")
    new_adapter = patch_adapter(adapter)
    new_app = patch_app(app)
    new_lab = patch_lab(lab)
    adapter_path.write_text(new_adapter, encoding="utf-8")
    app_path.write_text(new_app, encoding="utf-8")
    lab_path.write_text(new_lab, encoding="utf-8")

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", type=Path, required=True)
    args = parser.parse_args()
    apply(args.app_dir)
    print("E7 MapLibre release-before-decompress experiment applied")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
