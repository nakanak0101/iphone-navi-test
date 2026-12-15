#!/usr/bin/env python3
"""Add crash-loop-safe, explicit-retry startup for the large offline road graph."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys


HELPERS = """  const GRAPH_BOOT_MARKER_KEY = "iphone-navi:graph-boot:v1";
  let graphBootAttempt = null;
  let graphBootSafeMode = false;

  function readGraphBootAttempt() {
    try {
      const raw = localStorage.getItem(GRAPH_BOOT_MARKER_KEY);
      if (raw == null) return null;
      const marker = JSON.parse(raw);
      if (!marker || marker.schemaVersion !== 1 || typeof marker.region !== "string" ||
          typeof marker.phase !== "string" || !Number.isFinite(marker.attemptedAt)) {
        return { schemaVersion: 1, region: "chiba", phase: "invalid-marker", attemptedAt: Date.now() };
      }
      return marker;
    } catch (_) {
      return { schemaVersion: 1, region: "chiba", phase: "storage-unavailable", attemptedAt: Date.now() };
    }
  }

  function beginGraphBootAttempt(region) {
    graphBootAttempt = {
      schemaVersion: 1,
      region,
      buildId: document.documentElement?.dataset?.buildId || "unknown",
      phase: "fetch",
      attemptedAt: Date.now()
    };
    try {
      localStorage.setItem(GRAPH_BOOT_MARKER_KEY, JSON.stringify(graphBootAttempt));
    } catch (error) {
      graphBootSafeMode = true;
      graphBootAttempt = null;
      throw new Error("起動保護用の保存領域を利用できません。道路データの自動読み込みを停止しました");
    }
  }

  function setGraphBootPhase(phase) {
    if (!graphBootAttempt) throw new Error("道路データ起動マーカーがありません");
    graphBootAttempt.phase = phase;
    try {
      localStorage.setItem(GRAPH_BOOT_MARKER_KEY, JSON.stringify(graphBootAttempt));
    } catch (_) {
      graphBootSafeMode = true;
      throw new Error("起動保護マーカーを更新できません。道路データの読み込みを中止しました");
    }
  }

  function clearGraphBootAttempt() {
    try {
      localStorage.removeItem(GRAPH_BOOT_MARKER_KEY);
    } catch (_) {
      graphBootSafeMode = true;
      throw new Error("起動保護マーカーを解除できません。安全のためSafe Modeを維持します");
    }
    graphBootAttempt = null;
    graphBootSafeMode = false;
    const retry = $("retryGraphBoot");
    if (retry) retry.hidden = true;
    $("routeBtn").disabled = false;
    $("demoBtn").disabled = false;
  }

  function showGraphBootSafeMode(message) {
    graphBootSafeMode = true;
    $("routeBtn").disabled = true;
    $("demoBtn").disabled = true;
    $("retryGraphBoot").hidden = false;
    $("turnInstruction").textContent = "道路データ Safe Mode";
    status(message);
  }
"""

def patch_app(source: str) -> str:
    if "const GRAPH_BOOT_MARKER_KEY = \"iphone-navi:graph-boot:v1\";" in source:
        required = (
            "function readGraphBootAttempt()",
            "function beginGraphBootAttempt(region)",
            "function setGraphBootPhase(phase)",
            "function clearGraphBootAttempt()",
            "function showGraphBootSafeMode(message)",
            "if (graphBootSafeMode) { status(\"道路データはSafe Mode中です。設定から手動で再試行してください\"); return; }",
            'const priorGraphBootAttempt = readGraphBootAttempt();',
            'retryGraphBootButton = $("retryGraphBoot")',
            'const saved = await NaviDataManager.installed("chiba");',
            "await loadOfflineRegion(\"chiba\");",
            "graph=NaviOSMGraph.toGraph(raw);",
            "raw=null;",
            "Number(graph.metadata?.restrictionRelationsFound||0)",
        )
        missing = [item for item in required if item not in source]
        if missing:
            raise ValueError("Safe Mode patch is incomplete: " + ", ".join(missing))
        return source

    load_old = """  async function loadOfflineRegion(region){
    const blob=await NaviDataManager.getAsset(region,region+"-routing");
    if(!blob)throw new Error("道路データが保存されていません");
    const raw=JSON.parse(await decodePackageJSON(blob));
    graph=NaviOSMGraph.toGraph(raw);"""
    load_new = """  async function loadOfflineRegion(region){
    beginGraphBootAttempt(region);
    setGraphBootPhase("fetch");
    const blob=await NaviDataManager.getAsset(region,region+"-routing");
    if(!blob)throw new Error("道路データが保存されていません");
    setGraphBootPhase("decompress");
    const decoded=await decodePackageJSON(blob);
    setGraphBootPhase("parse");
    let raw=JSON.parse(decoded);
    setGraphBootPhase("convert");
    graph=NaviOSMGraph.toGraph(raw);
    raw=null;
    setGraphBootPhase("poi");"""
    if source.count(load_old) != 1:
        raise ValueError("Expected exactly one known offline graph load block")
    patched = source.replace(load_old, load_new, 1)

    old_poi = '    activePois=poiBlob?JSON.parse(await decodePackageJSON(poiBlob)):[];\n    const addressBlob='
    new_poi = '    activePois=poiBlob?JSON.parse(await decodePackageJSON(poiBlob)):[];\n    setGraphBootPhase("addresses");\n    const addressBlob='
    if patched.count(old_poi) != 1:
        raise ValueError("Expected exactly one POI/address transition")
    patched = patched.replace(old_poi, new_poi, 1)

    old_tiles = '    activeAddresses=addressBlob?JSON.parse(await decodePackageJSON(addressBlob)):[];\n    const restrictions='
    new_tiles = '    activeAddresses=addressBlob?JSON.parse(await decodePackageJSON(addressBlob)):[];\n    setGraphBootPhase("tiles");\n    const restrictions='
    if patched.count(old_tiles) != 1:
        raise ValueError("Expected exactly one address/tile transition")
    patched = patched.replace(old_tiles, new_tiles, 1)

    old_metadata = (
        "    const restrictions=Number(raw.metadata?.restrictionRelationsFound||0);\\n"
        "    const compiled=Number(raw.metadata?.turnRestrictionsCompiled||raw.turnRestrictions?.length||0);\\n"
        "    const unsupported=Number(raw.metadata?.turnRestrictionsUnsupported||0);\\n"
        "    const outside=Number(raw.metadata?.turnRestrictionsOutsideGraph||0);"
    )
    new_metadata = (
        "    const restrictions=Number(graph.metadata?.restrictionRelationsFound||0);\\n"
        "    const compiled=Number(graph.metadata?.turnRestrictionsCompiled||graph.turnRestrictions?.length||0);\\n"
        "    const unsupported=Number(graph.metadata?.turnRestrictionsUnsupported||0);\\n"
        "    const outside=Number(graph.metadata?.turnRestrictionsOutsideGraph||0);"
    )
    if patched.count(old_metadata) != 1:
        raise ValueError("Expected exactly one routing metadata block after raw release")
    patched = patched.replace(old_metadata, new_metadata, 1)

    old_return = '    }\n    return graph;\n  }\n  async function decodePackageJSON(blob){'
    new_return = '    }\n    clearGraphBootAttempt();\n    return graph;\n  }\n  async function decodePackageJSON(blob){'
    if patched.count(old_return) != 1:
        raise ValueError("Expected exactly one offline graph completion block")
    patched = patched.replace(old_return, new_return, 1)

    route_anchor = '  function routeTo(destination){\n    let result=null;'
    route_replacement = '  function routeTo(destination){\n    if (graphBootSafeMode) { status("道路データはSafe Mode中です。設定から手動で再試行してください"); return; }\n    let result=null;'
    if patched.count(route_anchor) != 1:
        raise ValueError("Expected exactly one routeTo function")
    patched = patched.replace(route_anchor, route_replacement, 1)

    startup_anchor = '  $("destinationInput").value="千葉駅";\n  // Restore a previously downloaded region on every launch.'
    if patched.count(startup_anchor) != 1:
        raise ValueError("Expected exactly one offline startup section")
    patched = patched.replace(
        startup_anchor,
        HELPERS + '\n  $("destinationInput").value="千葉駅";\n  // Restore a previously downloaded region on every launch.',
        1
    )

    download_catch_old = '''    }catch(e){
      $("downloadStatus").textContent=e.name==="AbortError"?"ダウンロードを中止しました":e.message;
    }finally{btn.disabled=false;$("cancelDownload").disabled=true;refreshStorage()}'''
    download_catch_new = '''    }catch(e){
      $("downloadStatus").textContent=e.name==="AbortError"?"ダウンロードを中止しました":e.message;
      if (readGraphBootAttempt()) showGraphBootSafeMode("道路データ読み込みに失敗しました。自動再試行を停止しました: " + e.message);
    }finally{btn.disabled=false;$("cancelDownload").disabled=true;refreshStorage()}'''
    if patched.count(download_catch_old) != 1:
        raise ValueError("Expected exactly one region download error handler")
    patched = patched.replace(download_catch_old, download_catch_new, 1)

    boot_old = """  (async()=>{
    try{
      const saved=await NaviDataManager.installed("chiba");
      if(saved){
        status("保存済みの千葉県データを読み込み中…");
        await loadOfflineRegion("chiba");
        $("turnInstruction").textContent="目的地を入力してください";
        status("千葉県の保存済みオフラインデータを読み込みました。GPS測位後に目的地を検索できます");
      }else{
        routeTo("千葉駅");
      }
    }catch(error){
      console.warn("Offline region restore failed",error);
      status("保存データの読み込みに失敗しました。設定から再ダウンロードしてください: "+error.message);
      routeTo("千葉駅");
    }
  })();"""
    boot_new = """  const retryGraphBootButton = $("retryGraphBoot");
  retryGraphBootButton.addEventListener("click", async () => {
    retryGraphBootButton.disabled = true;
    status("保存済み道路データの状態を確認しています…");
    try {
      const saved = await NaviDataManager.installed("chiba");
      if (!saved) {
        throw new Error("千葉県のオフラインデータが見つかりません。先に地域データをダウンロードしてください");
      }
      await loadOfflineRegion("chiba");
      $("turnInstruction").textContent = "目的地を入力してください";
      status("千葉県の保存済みオフラインデータを再読み込みしました");
    } catch (error) {
      console.warn("Manual offline region retry failed", error);
      showGraphBootSafeMode("道路データの再読み込みに失敗しました。Safe Modeを維持します: " + error.message);
    } finally {
      retryGraphBootButton.disabled = false;
    }
  });

  const priorGraphBootAttempt = readGraphBootAttempt();
  if (priorGraphBootAttempt) {
    showGraphBootSafeMode("前回の道路データ読み込みが完了していません（" + priorGraphBootAttempt.phase + "）。自動再試行を停止しました。設定から手動で再試行できます");
  } else {
    (async()=>{
      try{
        const saved=await NaviDataManager.installed("chiba");
        if(saved){
          status("保存済みの千葉県データを読み込み中…");
          await loadOfflineRegion("chiba");
          $("turnInstruction").textContent="目的地を入力してください";
          status("千葉県の保存済みオフラインデータを読み込みました。GPS測位後に目的地を検索できます");
        }else{
          routeTo("千葉駅");
        }
      }catch(error){
        console.warn("Offline region restore failed",error);
        showGraphBootSafeMode("保存データの読み込みに失敗しました。自動再試行を停止しました: " + error.message);
      }
    })();
  }"""
    if patched.count(boot_old) != 1:
        raise ValueError("Expected exactly one automatic offline restore block")
    return patched.replace(boot_old, boot_new, 1)


def patch_index(source: str) -> str:
    marker = 'id="retryGraphBoot"'
    if marker in source:
        return source
    anchor = '<div id="downloadStatus" class="download-status" role="status">地域データはまだ保存されていません。</div>'
    if source.count(anchor) != 1:
        raise ValueError("Expected exactly one download status element in index.html")
    button = anchor + '\n      <button id="retryGraphBoot" class="primary" type="button" hidden>保存済み道路データを手動で再読み込み</button>'
    return source.replace(anchor, button, 1)


def patch_app_dir(app_dir: Path) -> bool:
    app_path = app_dir / "js" / "app.js"
    index_path = app_dir / "index.html"
    if not app_path.is_file() or not index_path.is_file():
        raise FileNotFoundError("Expected js/app.js and index.html")
    app_old = app_path.read_text(encoding="utf-8")
    index_old = index_path.read_text(encoding="utf-8")
    app_new = patch_app(app_old)
    index_new = patch_index(index_old)
    if app_new != app_old:
        app_path.write_text(app_new, encoding="utf-8")
    if index_new != index_old:
        index_path.write_text(index_new, encoding="utf-8")
    return app_new != app_old or index_new != index_old


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    args = parser.parse_args()
    changed = patch_app_dir(args.app_dir)
    print("Safe Mode startup patch " + ("applied" if changed else "already applied"))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
