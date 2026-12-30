#!/usr/bin/env python3
"""Improve truthful installed-record wording and Safe Mode partial-data action."""
from __future__ import annotations
import argparse
import os
import stat
import tempfile
from pathlib import Path

OLD_STATUS = '''  let installedStatusRevision=0;
  async function refreshInstalledStatus(){
    const revision=++installedStatusRevision;
    const button=$("downloadRegion");
    if(button&&button.disabled)return;
    const region=selectedRegion();
    try{
      const inspection=await NaviDataManager.inspectInstalled(region);
      if(revision!==installedStatusRevision||(button&&button.disabled)||region!==selectedRegion())return;
      const name=regionName[region]||region;
      if(inspection.status==="complete"){
        $("downloadStatus").textContent=name+" 保存済み · "+inspection.presentFiles+"/"+inspection.expectedFiles+"ファイル確認 · "+inspection.version;
      }else if(inspection.status==="partial"){
        $("downloadStatus").textContent=name+" 一部のみ保存（"+inspection.presentFiles+"/"+inspection.expectedFiles+"ファイル確認）· 再ダウンロードが必要";
      }else{
        $("downloadStatus").textContent=name+" は未保存です";
      }
    }catch(error){
      if(revision===installedStatusRevision&&!(button&&button.disabled))
        $("downloadStatus").textContent="保存状態を確認できません: "+(error&&error.message?error.message:"ストレージエラー");
    }
  }'''

NEW_STATUS = '''  function formatInstalledStatus(region,inspection){
    const validCount=value=>Number.isSafeInteger(value)&&value>=0;
    if(!inspection||typeof inspection!=="object"||
        !["complete","partial","missing"].includes(inspection.status)||
        !validCount(inspection.expectedFiles)||
        !validCount(inspection.presentFiles)||
        !validCount(inspection.missingCount)||
        inspection.presentFiles>inspection.expectedFiles){
      throw new TypeError("invalid installed inspection");
    }
    if(inspection.status==="complete"){
      if(inspection.expectedFiles<1||inspection.presentFiles!==inspection.expectedFiles||
          inspection.missingCount!==0||typeof inspection.version!=="string"||!inspection.version){
        throw new TypeError("invalid complete inspection");
      }
    }else if(inspection.status==="missing"){
      if(inspection.expectedFiles!==0||inspection.presentFiles!==0||inspection.missingCount!==0){
        throw new TypeError("invalid missing inspection");
      }
    }else if(inspection.missingCount===0&&inspection.presentFiles===inspection.expectedFiles){
      throw new TypeError("invalid partial inspection");
    }

    const name=regionName[region]||region;
    if(inspection.status==="complete"){
      return name+" 保存済み · "+inspection.presentFiles+"/"+inspection.expectedFiles+"件の保存記録を確認 · "+inspection.version;
    }
    if(inspection.status==="partial"){
      return name+" 一部のみ保存（"+inspection.presentFiles+"/"+inspection.expectedFiles+"件の保存記録を確認）· 設定から再ダウンロードしてください";
    }
    return name+" は未保存です";
  }

  let installedStatusRevision=0;
  async function refreshInstalledStatus(){
    const revision=++installedStatusRevision;
    const button=$("downloadRegion");
    if(button&&button.disabled)return;
    const region=selectedRegion();
    try{
      const inspection=await NaviDataManager.inspectInstalled(region);
      const message=formatInstalledStatus(region,inspection);
      if(revision!==installedStatusRevision||(button&&button.disabled)||region!==selectedRegion())return;
      $("downloadStatus").textContent=message;
    }catch(_){
      if(revision===installedStatusRevision&&!(button&&button.disabled))
        $("downloadStatus").textContent="保存状態を確認できません（内部エラー）";
    }
  }'''

OLD_CLEAR_RETRY = '''    const retry = $("retryGraphBoot");
    if (retry) retry.hidden = true;
    const notice = $("graphBootSafeNotice");'''

NEW_CLEAR_RETRY = '''    const retry = $("retryGraphBoot");
    if (retry) {
      retry.hidden = true;
      retry.dataset.action = "retry";
      retry.textContent = "道路データを再試行";
    }
    const notice = $("graphBootSafeNotice");'''

OLD_SHOW_SAFE = '''  function showGraphBootSafeMode(message) {
    graphBootSafeMode = true;
    recordGraphBootFailure(graphBootAttempt);
    refreshBootProbe("safe");
    const safeMessage = graphBootSafeModeMessage(message);
    $("routeBtn").disabled = true;
    $("demoBtn").disabled = true;
    const notice = $("graphBootSafeNotice");
    if (notice) notice.hidden = false;
    const messageNode = $("graphBootSafeMessage");
    if (messageNode) messageNode.textContent = safeMessage;
    $("retryGraphBoot").hidden = false;
    $("turnInstruction").textContent = "道路データ Safe Mode";
    status(safeMessage);
  }'''

NEW_SHOW_SAFE = '''  function showGraphBootSafeMode(message, options = {}) {
    graphBootSafeMode = true;
    recordGraphBootFailure(graphBootAttempt);
    refreshBootProbe("safe");
    const safeMessage = graphBootSafeModeMessage(message);
    $("routeBtn").disabled = true;
    $("demoBtn").disabled = true;
    const notice = $("graphBootSafeNotice");
    if (notice) notice.hidden = false;
    const messageNode = $("graphBootSafeMessage");
    if (messageNode) messageNode.textContent = safeMessage;
    const retryButton = $("retryGraphBoot");
    const action = options && options.action === "settings" ? "settings" : "retry";
    retryButton.dataset.action = action;
    retryButton.textContent = action === "settings" ? "設定を開く" : "道路データを再試行";
    retryButton.hidden = false;
    $("turnInstruction").textContent = "道路データ Safe Mode";
    status(safeMessage);
  }'''

OLD_RETRY_START = '''  retryGraphBootButton.addEventListener("click", async () => {
    retryGraphBootButton.disabled = true;'''

NEW_RETRY_START = '''  retryGraphBootButton.addEventListener("click", async () => {
    if (retryGraphBootButton.dataset.action === "settings") {
      $("settingsBtn").click();
      return;
    }
    retryGraphBootButton.disabled = true;'''

OLD_RETRY_PARTIAL = '''      if (inspection.status === "partial") {
        await loadOfflineMapOnly("chiba");
        $("turnInstruction").textContent = "道路データ Safe Mode";
        status("道路データが一部欠損しています。地図のみ表示中です。設定から地域データを再ダウンロードしてください");
        return;
      }'''

NEW_RETRY_PARTIAL = '''      if (inspection.status === "partial") {
        showGraphBootSafeMode(
          "道路データが一部欠損しています。設定を開いて保存状態を確認してください",
          { action: "settings" }
        );
        await loadOfflineMapOnly("chiba");
        status("地図のみ表示中です。設定から地域データを再ダウンロードしてください");
        return;
      }'''

OLD_STARTUP_PARTIAL = '''        }else if(inspection.status==="partial"){
          showGraphBootSafeMode("千葉県の保存データが一部欠損しています。道路データは読み込まず、地図のみで起動します");
          try{'''

NEW_STARTUP_PARTIAL = '''        }else if(inspection.status==="partial"){
          showGraphBootSafeMode(
            "千葉県の保存データが一部欠損しています。設定を開いて保存状態を確認してください",
            { action: "settings" }
          );
          try{'''

def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count=source.count(old)
    if count!=1:
        raise ValueError(f"{label}: expected one exact anchor, found {count}")
    return source.replace(old,new,1)

def patch_app(source: str) -> str:
    if "function formatInstalledStatus(region,inspection)" not in source:
        source=replace_once(source,OLD_STATUS,NEW_STATUS,"truthful installed status and invalid-shape handling")
    elif "件の保存記録を確認" not in source or "内部エラー" not in source:
        raise ValueError("existing installed status formatter is incomplete")
    source=replace_once(source,OLD_CLEAR_RETRY,NEW_CLEAR_RETRY,"reset Safe Mode button action")
    source=replace_once(source,OLD_SHOW_SAFE,NEW_SHOW_SAFE,"allow Safe Mode action selection")
    source=replace_once(source,OLD_RETRY_START,NEW_RETRY_START,"open Settings instead of repeating partial check")
    source=replace_once(source,OLD_RETRY_PARTIAL,NEW_RETRY_PARTIAL,"partial retry opens Settings")
    source=replace_once(source,OLD_STARTUP_PARTIAL,NEW_STARTUP_PARTIAL,"partial startup presents Settings action")
    required=[
        '件の保存記録を確認',
        '保存状態を確認できません（内部エラー）',
        'retryButton.dataset.action = action',
        'retryGraphBootButton.dataset.action === "settings"',
        '{ action: "settings" }',
        'retry.textContent = "道路データを再試行"',
    ]
    missing=[item for item in required if item not in source]
    if missing:
        raise ValueError("installed status UI patch incomplete: "+", ".join(missing))
    return source

def write_atomic(path: Path, content: str) -> None:
    mode=stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    fd,temp=tempfile.mkstemp(prefix=path.name+".",suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8",newline="") as stream:
            stream.write(content)
        os.chmod(temp,mode)
        os.replace(temp,path)
    except Exception:
        try: os.unlink(temp)
        except OSError: pass
        raise

def patch_dir(root: Path) -> bool:
    path=root/"js/app.js"
    if not path.is_file(): raise FileNotFoundError(str(path))
    before=path.read_text(encoding="utf-8")
    after=patch_app(before)
    if before==after: return False
    write_atomic(path,after)
    return True

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir",required=True,type=Path)
    args=parser.parse_args()
    changed=patch_dir(args.app_dir)
    print("Installed status UI patch "+("applied" if changed else "already applied"))

if __name__=="__main__":
    main()
