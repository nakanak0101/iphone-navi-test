#!/usr/bin/env python3
"""Add crash-loop-safe, user-triggered recovery around offline graph loading."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

MARKER = "const GRAPH_BOOT_KEY = \"iphone-navi:graph-boot:v1\";"


def patch_index(source: str) -> str:
    button = '<button id="retryGraphLoad" type="button" hidden>道路データを再読み込み</button>'
    if 'id="retryGraphLoad"' in source:
        return source
    anchor = '      <div class="status-line" id="statusLine">'
    if source.count(anchor) != 1:
        raise ValueError("Expected one statusLine element in index.html")
    return source.replace(anchor, "      " + button + "\n" + anchor, 1)


def patch_app(source: str) -> str:
    if MARKER in source:
        required = (
            "function readGraphBootMarker()",
            "function setGraphBootPhase(marker,phase)",
            "function activateGraphSafeMode(message)",
            "function completeGraphBoot(marker)",
            'if(graphBootSafeMode){status("道路データの安全モード中です。再読み込みを実行してください");return;}',
            'const pendingGraphBoot=readGraphBootMarker();',
            '$("retryGraphLoad").addEventListener("click"',
        )
        missing = [item for item in required if item not in source]
        if missing:
            raise ValueError("Safe Mode patch is partial: " + ", ".join(missing))
        return source

    state_anchor = '  const $=id=>document.getElementById(id);'
    state_insert = '''  const $=id=>document.getElementById(id);
  const GRAPH_BOOT_KEY = "iphone-navi:graph-boot:v1";
  let graphBootSafeMode = false;
  function readGraphBootMarker(){
    try{
      const raw=window.localStorage.getItem(GRAPH_BOOT_KEY);
      if(!raw)return null;
      const marker=JSON.parse(raw);
      if(!marker||marker.schemaVersion!==1||typeof marker.region!=="string"||
         typeof marker.phase!=="string"||!Number.isFinite(marker.attemptedAt))
        return {schemaVersion:0,phase:"状態不明"};
      return marker;
    }catch(_){return {schemaVersion:0,phase:"状態不明"}}
  }
  function setGraphBootPhase(marker,phase){
    marker.phase=phase;
    marker.updatedAt=Date.now();
    window.localStorage.setItem(GRAPH_BOOT_KEY,JSON.stringify(marker));
  }
  function activateGraphSafeMode(message){
    graphBootSafeMode=true;
    const retry=$("retryGraphLoad");
    if(retry)retry.hidden=false;
    status(message);
  }
  function completeGraphBoot(marker){
    window.localStorage.removeItem(GRAPH_BOOT_KEY);
    graphBootSafeMode=false;
    const retry=$("retryGraphLoad");
    if(retry)retry.hidden=true;
  }
'''
    if source.count(state_anchor) != 1:
        raise ValueError("Expected one app state initialization anchor")
    patched = source.replace(state_anchor, state_insert, 1)

    load_start = "  async function loadOfflineRegion(region){\n"
    load_end = "    return graph;\n  }\n  async function decodePackageJSON(blob){"
    if patched.count(load_start) != 1 or patched.count(load_end) != 1:
        raise ValueError("Expected one known loadOfflineRegion function")

    # Write the marker before the first large asset fetch. Every phase update is
    # synchronous and contains only build/region/phase metadata, never user data.
    patched = patched.replace(
        load_start + "    const blob=await NaviDataManager.getAsset(region,region+\"-routing\");",
        load_start +
        "    const marker={schemaVersion:1,region,buildId:document.documentElement.dataset.buildId||\"navi-v162\",phase:\"fetch\",attemptedAt:Date.now()};\n"
        "    try{window.localStorage.setItem(GRAPH_BOOT_KEY,JSON.stringify(marker));}\n"
        "    catch(_){activateGraphSafeMode(\"道路データの安全確認情報を保存できないため、読み込みを停止しました\");throw new Error(\"安全モード情報を保存できません\")}\n"
        "    try{\n"
        "    setGraphBootPhase(marker,\"fetch\");\n"
        "    const blob=await NaviDataManager.getAsset(region,region+\"-routing\");",
        1
    )

    old_parse = "    let raw=JSON.parse(await decodePackageJSON(blob));\n    graph=NaviOSMGraph.toGraph(raw,{consume:true});\n    raw=null;"
    new_parse = (
        "    setGraphBootPhase(marker,\"decompress\");\n"
        "    const graphText=await decodePackageJSON(blob);\n"
        "    setGraphBootPhase(marker,\"parse\");\n"
        "    let raw=JSON.parse(graphText);\n"
        "    setGraphBootPhase(marker,\"convert\");\n"
        "    graph=NaviOSMGraph.toGraph(raw,{consume:true});\n"
        "    raw=null;\n"
        "    setGraphBootPhase(marker,\"index\");"
    )
    if patched.count(old_parse) != 1:
        raise ValueError("Expected one consuming graph parse/conversion block")
    patched = patched.replace(old_parse, new_parse, 1)

    if patched.count(load_end) != 1:
        raise ValueError("loadOfflineRegion end anchor changed during patch")
    patched = patched.replace(
        load_end,
        "    completeGraphBoot(marker);\n"
        "    return graph;\n"
        "    }catch(error){activateGraphSafeMode(\"道路データの読み込みを完了できませんでした。保存データは保持されています。再試行できます\");throw error}\n"
        "  }\n"
        "  async function decodePackageJSON(blob){",
        1
    )

    route_anchor = "  function routeTo(destination){\n    let result=null;"
    route_guard = (
        "  function routeTo(destination){\n"
        '    if(graphBootSafeMode){status("道路データの安全モード中です。再読み込みを実行してください");return;}\n'
        "    let result=null;"
    )
    if patched.count(route_anchor) != 1:
        raise ValueError("Expected one routeTo entry point")
    patched = patched.replace(route_anchor, route_guard, 1)

    startup_anchor = '''  (async()=>{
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
  })();'''
    startup_replacement = '''  const pendingGraphBoot=readGraphBootMarker();
  if(pendingGraphBoot){
    activateGraphSafeMode("前回の道路データ読み込みが完了していません（"+pendingGraphBoot.phase+"）。保存データは削除していません。再試行してください");
  }else{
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
        activateGraphSafeMode("保存済み道路データの読み込みに失敗しました。データは保持しています。再試行してください: "+error.message);
      }
    })();
  }
  $("retryGraphLoad").addEventListener("click",async()=>{
    const button=$("retryGraphLoad");
    if(button.disabled)return;
    button.disabled=true;
    try{
      const saved=await NaviDataManager.installed("chiba");
      if(!saved)throw new Error("千葉県の保存済みデータが見つかりません。設定からダウンロードしてください");
      await loadOfflineRegion("chiba");
      $("turnInstruction").textContent="目的地を入力してください";
      status("保存済み道路データを再読み込みしました");
    }catch(error){
      activateGraphSafeMode("再読み込みに失敗しました。保存データは保持しています: "+error.message);
    }finally{button.disabled=false}
  });'''
    if patched.count(startup_anchor) != 1:
        raise ValueError("Expected one known automatic region-restore block")
    patched = patched.replace(startup_anchor, startup_replacement, 1)
    return patched


def patch_app_dir(app_dir: Path) -> bool:
    app_path=app_dir/"js"/"app.js"
    index_path=app_dir/"index.html"
    if not app_path.is_file() or not index_path.is_file():
        raise FileNotFoundError("Expected js/app.js and index.html")
    app_old=app_path.read_text(encoding="utf-8")
    index_old=index_path.read_text(encoding="utf-8")
    app_new=patch_app(app_old)
    index_new=patch_index(index_old)
    changed=app_new!=app_old or index_new!=index_old
    if app_new!=app_old: app_path.write_text(app_new,encoding="utf-8",newline="\n")
    if index_new!=index_old: index_path.write_text(index_new,encoding="utf-8",newline="\n")
    return changed


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir",required=True,type=Path)
    args=parser.parse_args()
    changed=patch_app_dir(args.app_dir.resolve())
    print("Graph Safe Mode patch "+("applied" if changed else "already applied"))
    return 0


if __name__=="__main__":
    try: raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}",file=sys.stderr)
        raise SystemExit(1)
