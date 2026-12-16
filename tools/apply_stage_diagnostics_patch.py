#!/usr/bin/env python3
"""Add privacy-safe, local-only stage timings without editing graph/router/navigation sources."""
from __future__ import annotations
import argparse
from pathlib import Path
import sys

DIAGNOSTICS_JS = r'''(() => {
  "use strict";
  // Monotonic clock: all runtime durations are measured with performance.now().
  const perf = window.performance || (typeof performance !== "undefined" ? performance : null);
  const labels = {
    "routing.asset_lookup": "道路データ IndexedDB取得",
    "routing.decompress_text": "道路gzip展開・テキスト化",
    "routing.json_parse": "道路JSON.parse",
    "routing.graph_convert": "道路グラフ変換・空間索引生成",
    "poi.decompress_text": "POI gzip展開・テキスト化",
    "poi.json_parse": "POI JSON.parse",
    "addresses.decompress_text": "住所gzip展開・テキスト化",
    "addresses.json_parse": "住所 JSON.parse",
    "search.first_call_index_plus_query": "初回検索（遅延index生成＋検索）",
    "search.cached_query": "2回目以降の検索",
    "gps.nearest_segments": "GPS nearestSegments",
    "route.start_nearest_segments": "経路開始地点 nearestSegments",
    "route.destination_nearest_segments": "目的地 nearestSegments",
    "routing.find_path": "findPath 経路探索"
  };
  const stats = Object.create(null);
  let firstSearch = true;
  let buildInfoPromise = null;

  function now() {
    try { return perf && typeof perf.now === "function" ? perf.now() : null; }
    catch (_) { return null; }
  }

  function record(stage, elapsed, assetBlobBytes) {
    try {
      if (!Object.prototype.hasOwnProperty.call(labels, stage) || !Number.isFinite(elapsed)) return;
      let item = stats[stage];
      if (!item) item = stats[stage] = { count: 0, totalMs: 0, lastMs: 0, maxMs: 0, assetBlobBytes: null };
      const ms = Math.max(0, elapsed);
      item.count += 1;
      item.totalMs += ms;
      item.lastMs = ms;
      item.maxMs = Math.max(item.maxMs, ms);
      if (Number.isSafeInteger(assetBlobBytes) && assetBlobBytes >= 0) item.assetBlobBytes = assetBlobBytes;
      render();
    } catch (_) { /* Diagnostics must never affect navigation. */ }
  }

  function measure(stage, fn, metadata = {}) {
    const start = now();
    try { return fn(); }
    finally {
      if (start !== null) {
        const end = now();
        if (end !== null) record(stage, end - start, metadata.assetBlobBytes);
      }
    }
  }

  async function measureAsync(stage, fn, metadata = {}) {
    const start = now();
    try { return await fn(); }
    finally {
      if (start !== null) {
        const end = now();
        if (end !== null) record(stage, end - start, metadata.assetBlobBytes);
      }
    }
  }

  function wrap(target, method, stageOrSelector) {
    if (!target || typeof target[method] !== "function" || target[method].__naviStageWrapped) return;
    const original = target[method];
    const wrapped = function (...args) {
      let stage;
      try { stage = typeof stageOrSelector === "function" ? stageOrSelector() : stageOrSelector; }
      catch (_) { return Reflect.apply(original, this, args); }
      return measure(stage, () => Reflect.apply(original, this, args));
    };
    Object.defineProperty(wrapped, "__naviStageWrapped", { value: true });
    target[method] = wrapped;
  }

  function snapshot() {
    const result = Object.create(null);
    for (const stage of Object.keys(stats)) {
      const item = stats[stage];
      result[stage] = {
        count: item.count,
        totalMs: Number(item.totalMs.toFixed(2)),
        lastMs: Number(item.lastMs.toFixed(2)),
        averageMs: Number((item.totalMs / item.count).toFixed(2)),
        maxMs: Number(item.maxMs.toFixed(2)),
        assetBlobBytes: item.assetBlobBytes
      };
    }
    return result;
  }

  async function loadBuildInfo() {
    if (!buildInfoPromise) {
      buildInfoPromise = (async () => {
        try {
          const response = await fetch("./data/build-info.json", { cache: "no-store" });
          if (!response.ok) return null;
          const info = await response.json();
          if (!info || typeof info.sourceCommit !== "string" || typeof info.workflowRunId !== "string") return null;
          return { sourceCommit: info.sourceCommit, workflowRunId: info.workflowRunId, runAttempt: String(info.runAttempt ?? "") };
        } catch (_) { return null; }
      })();
    }
    return buildInfoPromise;
  }

  // performance.memory, when exposed, is JavaScript heap only; it is not WebKit process RAM.
  function heapLabel() {
    try {
      const memory = perf && perf.memory;
      if (!memory || !Number.isFinite(memory.usedJSHeapSize)) return "取得不可（Safariでは非対応の場合があります）";
      const mb = memory.usedJSHeapSize / (1024 * 1024);
      return mb.toFixed(1) + " MiB（JavaScript heapのみ）";
    } catch (_) { return "取得不可"; }
  }

  function render() {
    try {
      const panel = document.getElementById("diagnosticsPanel");
      if (!panel || !panel.open) return;
      const output = document.getElementById("diagnosticsOutput");
      if (output) {
        const current = snapshot();
        const lines = Object.keys(current).map(stage => {
          const s = current[stage];
          const bytes = s.assetBlobBytes == null ? "" : " · gzip/Blob " + s.assetBlobBytes.toLocaleString("en-US") + " B";
          return labels[stage] + " · 回数 " + s.count + " · 最新 " + s.lastMs + " ms · 平均 " + s.averageMs + " ms · 最大 " + s.maxMs + " ms" + bytes;
        });
        output.textContent = lines.length ? lines.join("\n") : "計測データはまだありません。道路データ読込・検索・経路探索後に更新してください。";
      }
      const heap = document.getElementById("diagnosticsHeap");
      if (heap) heap.textContent = heapLabel();
    } catch (_) { /* Diagnostics rendering is best-effort. */ }
  }

  async function refresh() {
    try {
      const info = await loadBuildInfo();
      const build = document.getElementById("diagnosticsBuild");
      if (build) build.textContent = info
        ? "Commit " + info.sourceCommit + " · CI Run " + info.workflowRunId + " · Attempt " + info.runAttempt
        : "build-info.json 未収録（配布Artifactで確認してください）";
      render();
    } catch (_) { /* No effect on the navigation path. */ }
  }

  wrap(window.NaviOSMGraph, "toGraph", "routing.graph_convert");
  wrap(window.NaviOSMGraph, "searchName", () => {
    if (firstSearch) { firstSearch = false; return "search.first_call_index_plus_query"; }
    return "search.cached_query";
  });
  wrap(window.NaviRouter, "findPath", "routing.find_path");

  const panel = document.getElementById("diagnosticsPanel");
  if (panel) panel.addEventListener("toggle", () => { if (panel.open) refresh(); });
  const refreshButton = document.getElementById("refreshDiagnostics");
  if (refreshButton) refreshButton.addEventListener("click", refresh);

  window.NaviDiagnostics = Object.freeze({ measure, measureAsync, snapshot, refresh });
})();
'''

def patch_app(source: str) -> str:
    marker = 'stageDiagnostics.measureAsync("routing.decompress_text"'
    if marker in source:
        required = (
            'stageDiagnostics.measure("routing.json_parse"',
            'stageDiagnostics.measure("route.start_nearest_segments"',
            'stageDiagnostics.measure("route.destination_nearest_segments"',
            'stageDiagnostics.measure("gps.nearest_segments"',
            'stageDiagnostics.measureAsync("poi.decompress_text"',
            'stageDiagnostics.measureAsync("addresses.decompress_text"',
            'const stageDiagnostics = window.NaviDiagnostics',
        )
        missing = [item for item in required if item not in source]
        if missing:
            raise ValueError("Stage diagnostics app patch is incomplete: " + ", ".join(missing))
        return source

    # Upgrade an earlier local-only POC revision safely and idempotently.
    legacy_marker = 'window.NaviDiagnostics.measureAsync("routing.decompress_text"'
    if legacy_marker in source:
        bootstrap = "(() => {\n  const $=id=>document.getElementById(id);"
        fallback = (
            "(() => {\n"
            "  const stageDiagnostics = window.NaviDiagnostics && typeof window.NaviDiagnostics.measure === \"function\" && typeof window.NaviDiagnostics.measureAsync === \"function\"\n"
            "    ? window.NaviDiagnostics\n"
            "    : Object.freeze({ measure: (_stage, fn) => fn(), measureAsync: (_stage, fn) => fn() });\n"
            "  const $=id=>document.getElementById(id);"
        )
        if source.count(bootstrap) != 1:
            raise ValueError("Expected one app bootstrap while upgrading the diagnostics POC")
        source = source.replace(bootstrap, fallback, 1)
        source = source.replace("window.NaviDiagnostics.measureAsync(", "stageDiagnostics.measureAsync(")
        source = source.replace("window.NaviDiagnostics.measure(", "stageDiagnostics.measure(")
        source = source.replace("{inputBytes:", "{assetBlobBytes:")
        return source

    bootstrap_old = "(() => {\n  const $=id=>document.getElementById(id);"
    bootstrap_new = (
        "(() => {\n"
        "  const stageDiagnostics = window.NaviDiagnostics && typeof window.NaviDiagnostics.measure === \"function\" && typeof window.NaviDiagnostics.measureAsync === \"function\"\n"
        "    ? window.NaviDiagnostics\n"
        "    : Object.freeze({ measure: (_stage, fn) => fn(), measureAsync: (_stage, fn) => fn() });\n"
        "  const $=id=>document.getElementById(id);"
    )
    if source.count(bootstrap_old) != 1:
        raise ValueError("Expected exactly one app diagnostics bootstrap anchor")
    source = source.replace(bootstrap_old, bootstrap_new, 1)

    replacements = [
        ('    const blob=await NaviDataManager.getAsset(region,region+"-routing");',
         '    const blob=await stageDiagnostics.measureAsync("routing.asset_lookup",()=>NaviDataManager.getAsset(region,region+"-routing"));'),
        ('    const decoded=await decodePackageJSON(blob);',
         '    const decoded=await stageDiagnostics.measureAsync("routing.decompress_text",()=>decodePackageJSON(blob),{assetBlobBytes:blob.size});'),
        ('    let raw=JSON.parse(decoded);',
         '    let raw=stageDiagnostics.measure("routing.json_parse",()=>JSON.parse(decoded),{assetBlobBytes:blob.size});'),
        ('    activePois=poiBlob?JSON.parse(await decodePackageJSON(poiBlob)):[];',
         '    const poiDecoded=poiBlob?await stageDiagnostics.measureAsync("poi.decompress_text",()=>decodePackageJSON(poiBlob),{assetBlobBytes:poiBlob.size}):"[]";\n    activePois=poiBlob?stageDiagnostics.measure("poi.json_parse",()=>JSON.parse(poiDecoded),{assetBlobBytes:poiBlob.size}):[];'),
        ('    activeAddresses=addressBlob?JSON.parse(await decodePackageJSON(addressBlob)):[];',
         '    const addressDecoded=addressBlob?await stageDiagnostics.measureAsync("addresses.decompress_text",()=>decodePackageJSON(addressBlob),{assetBlobBytes:addressBlob.size}):"[]";\n    activeAddresses=addressBlob?stageDiagnostics.measure("addresses.json_parse",()=>JSON.parse(addressDecoded),{assetBlobBytes:addressBlob.size}):[];'),
        ('      const startMatches=NaviOSMGraph.nearestSegments(graph,gps.lon,gps.lat,100,\n        Number.isFinite(gps.heading)&&Number.isFinite(gps.speed)&&gps.speed>1.5?gps.heading:null,8);',
         '      const startMatches=stageDiagnostics.measure("route.start_nearest_segments",()=>NaviOSMGraph.nearestSegments(graph,gps.lon,gps.lat,100,\n        Number.isFinite(gps.heading)&&Number.isFinite(gps.speed)&&gps.speed>1.5?gps.heading:null,8));'),
        ('      destinationSnaps=NaviOSMGraph.nearestSegments(graph,target.lon,target.lat,600,null,8);',
         '      destinationSnaps=stageDiagnostics.measure("route.destination_nearest_segments",()=>NaviOSMGraph.nearestSegments(graph,target.lon,target.lat,600,null,8));'),
        ('      const candidates=NaviOSMGraph.nearestSegments(graph,p.lon,p.lat,110,\n        Number.isFinite(p.heading)&&Number.isFinite(p.speed)&&p.speed>1.5?p.heading:null,8);',
         '      const candidates=stageDiagnostics.measure("gps.nearest_segments",()=>NaviOSMGraph.nearestSegments(graph,p.lon,p.lat,110,\n        Number.isFinite(p.heading)&&Number.isFinite(p.speed)&&p.speed>1.5?p.heading:null,8));'),
    ]
    patched = source
    for i, (old, new) in enumerate(replacements, 1):
        count = patched.count(old)
        if count != 1:
            raise ValueError(f"Expected unique stage timing anchor #{i}; found {count}")
        patched = patched.replace(old, new, 1)
    return patched


def patch_index(source: str) -> str:
    if 'id="diagnosticsPanel"' in source and 'js/stage-diagnostics.js' in source:
        return source
    close_anchor = '    <button id="closeSettings" class="primary">閉じる</button>'
    panel = '''    <details id="diagnosticsPanel">
      <summary>負荷診断（この端末内のみ）</summary>
      <p class="note">計測値はこの画面を開いたブラウザ内だけに保持し、送信しません。検索語・住所・GPS・目的地・経路情報は記録しません。</p>
      <p class="note" id="diagnosticsBuild">build-info.json を確認中…</p>
      <p class="note">JavaScript heap: <span id="diagnosticsHeap">取得中…</span></p>
      <p class="note">performance.memory はJavaScriptヒープ値のみです。WebKit全体のRAM・GPU・Blob等の使用量やプロセスピーク値ではありません。</p>
      <pre id="diagnosticsOutput">計測データはまだありません。</pre>
      <button id="refreshDiagnostics" type="button">診断を更新</button>
    </details>
'''
    if source.count(close_anchor) != 1: raise ValueError("Expected exactly one settings close button")
    source = source.replace(close_anchor, panel + close_anchor, 1)
    script_anchor = '<script src="js/app.js"></script>'
    if source.count(script_anchor) != 1: raise ValueError("Expected exactly one app.js script tag")
    return source.replace(script_anchor, '<script src="js/stage-diagnostics.js"></script>\n' + script_anchor, 1)


def patch_app_dir(app_dir: Path) -> bool:
    app_path, index_path, diag_path = app_dir / "js" / "app.js", app_dir / "index.html", app_dir / "js" / "stage-diagnostics.js"
    if not app_path.is_file() or not index_path.is_file(): raise FileNotFoundError("Expected js/app.js and index.html")
    old_app, old_index = app_path.read_text(encoding="utf-8"), index_path.read_text(encoding="utf-8")
    new_app, new_index = patch_app(old_app), patch_index(old_index)
    changed = new_app != old_app or new_index != old_index or not diag_path.exists()
    if new_app != old_app: app_path.write_text(new_app, encoding="utf-8", newline="\n")
    if new_index != old_index: index_path.write_text(new_index, encoding="utf-8", newline="\n")
    if not diag_path.exists(): diag_path.write_text(DIAGNOSTICS_JS, encoding="utf-8", newline="\n")
    elif diag_path.read_text(encoding="utf-8") != DIAGNOSTICS_JS: raise ValueError("Existing stage-diagnostics.js differs from the expected implementation")
    return changed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    args = parser.parse_args()
    changed = patch_app_dir(args.app_dir)
    print("Stage diagnostics patch " + ("applied" if changed else "already applied"))
    return 0

if __name__ == "__main__":
    try: raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
