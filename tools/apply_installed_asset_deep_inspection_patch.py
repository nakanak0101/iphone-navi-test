#!/usr/bin/env python3
"""Add opt-in, sequential Blob-size verification without mutating IndexedDB."""
from __future__ import annotations
import argparse
import os
import stat
import tempfile
from pathlib import Path

DEEP_HELPER = r'''  function createInspectionAbortError(){
    const error=new Error("保存データの詳細検査を中断しました");
    error.name="AbortError";
    return error;
  }

  async function readInspectionValue(storageKey,signal){
    if(signal?.aborted)throw createInspectionAbortError();
    const db=await openDB();
    return await new Promise((resolve,reject)=>{
      const tx=db.transaction(STORE);
      const request=tx.objectStore(STORE).get(storageKey);
      let settled=false;
      const cleanup=()=>{
        if(signal)signal.removeEventListener("abort",onAbort);
      };
      const finish=(callback,value)=>{
        if(settled)return;
        settled=true;
        cleanup();
        callback(value);
      };
      const onAbort=()=>{
        if(settled)return;
        try{tx.abort();}catch(_){}
        finish(reject,createInspectionAbortError());
      };
      if(signal)signal.addEventListener("abort",onAbort,{once:true});
      request.onsuccess=()=>finish(resolve,request.result??null);
      request.onerror=()=>finish(reject,request.error||new Error("保存データを読み出せません"));
      tx.onabort=()=>finish(reject,signal?.aborted?createInspectionAbortError():(tx.error||new Error("保存データ検査を中断しました")));
      tx.onerror=()=>finish(reject,tx.error||new Error("保存データ検査に失敗しました"));
    });
  }

  function inspectionAssetPriority(name){
    const value=String(name||"").toLowerCase();
    if(value.includes("poi"))return 0;
    if(value.includes("address"))return 1;
    if(value.includes("routing")||value.includes("route")||value.includes("graph"))return 3;
    return 2;
  }

  function storedByteLength(value){
    if(typeof Blob!=="undefined"&&value instanceof Blob)return value.size;
    if(value instanceof ArrayBuffer)return value.byteLength;
    if(ArrayBuffer.isView(value))return value.byteLength;
    return null;
  }

  async function inspectInstalledDeep(region,options={}){
    const signal=options&&options.signal;
    const onProgress=options&&typeof options.onProgress==="function"?options.onProgress:null;
    const base=await inspectInstalled(region);
    if(base.status==="missing"||!base.manifest){
      return {status:"missing",region,version:null,expectedFiles:0,checkedFiles:0,
        presentFiles:0,missingCount:0,mismatchCount:0,unverifiableCount:0,cancelled:false};
    }
    const manifest=base.manifest;
    const keys=Array.isArray(manifest.files)?manifest.files:[];
    const entries=[];
    let missingCount=0,mismatchCount=0,unverifiableCount=0,presentFiles=0,checkedFiles=0;
    let catalog=null;
    const report=phase=>{
      if(onProgress){
        try{onProgress({phase,checkedFiles,totalFiles:keys.length,
          mismatchCount,missingCount,unverifiableCount});}catch(_){}
      }
    };
    const isCancelled=()=>!!(signal&&signal.aborted);

    // Metadata is small. Read it sequentially and sort POI/address before routing.
    for(const key of keys){
      if(isCancelled()){
        return {status:"cancelled",region,version:manifest.version,expectedFiles:keys.length,
          checkedFiles,presentFiles,missingCount,mismatchCount,unverifiableCount,cancelled:true};
      }
      const meta=await readInspectionValue(key+":meta",signal);
      entries.push({key,meta,name:meta&&meta.name||"",priority:inspectionAssetPriority(meta&&meta.name)});
    }
    entries.sort((a,b)=>a.priority-b.priority);

    for(const entry of entries){
      if(isCancelled()){
        return {status:"cancelled",region,version:manifest.version,expectedFiles:keys.length,
          checkedFiles,presentFiles,missingCount,mismatchCount,unverifiableCount,cancelled:true};
      }
      const meta=entry.meta;
      if(!meta){
        missingCount++;checkedFiles++;report("checking");continue;
      }
      // Chunked PMTiles have already been checked key-by-key by inspectInstalled().
      // Never materialize the archive or its chunks for a byte-size check.
      if(meta.kind==="pmtiles-chunks"){
        presentFiles++;checkedFiles++;report("checking");continue;
      }

      let expectedBytes=Number(meta.bytes);
      if(!Number.isSafeInteger(expectedBytes)||expectedBytes<=0){
        if(!catalog){
          try{catalog=await getCatalog();}catch(_){catalog=null;}
        }
        const regionInfo=catalog&&catalog.regions&&catalog.regions[region];
        const files=regionInfo&&Array.isArray(regionInfo.files)?regionInfo.files:[];
        const catalogEntry=files.find(item=>item&&item.name===meta.name);
        expectedBytes=Number(catalogEntry&&catalogEntry.bytes);
      }

      if(!Number.isSafeInteger(expectedBytes)||expectedBytes<=0){
        unverifiableCount++;checkedFiles++;report("checking");continue;
      }

      // Exactly one normal asset payload is fetched at a time. Only Blob.size or
      // byteLength is read; no arrayBuffer(), text(), slice() or content hashing.
      let stored=await readInspectionValue(entry.key,signal);
      if(isCancelled()){
        stored=null;
        return {status:"cancelled",region,version:manifest.version,expectedFiles:keys.length,
          checkedFiles,presentFiles,missingCount,mismatchCount,unverifiableCount,cancelled:true};
      }
      const actualBytes=storedByteLength(stored);
      stored=null;
      if(actualBytes===null){
        missingCount++;
      }else if(actualBytes!==expectedBytes){
        mismatchCount++;
      }else{
        presentFiles++;
      }
      checkedFiles++;
      report("checking");
    }

    const initialPartial=base.status==="partial";
    const partial=initialPartial||missingCount>0||mismatchCount>0||unverifiableCount>0;
    report("complete");
    return {
      status:partial?"partial":"complete",region,version:manifest.version,
      expectedFiles:keys.length,checkedFiles,presentFiles,
      missingCount:Math.max(missingCount,base.missingCount||0),
      mismatchCount,unverifiableCount,cancelled:false
    };
  }
'''

APP_HELPER = r'''  let storedDataInspectionController=null;
  const lastDeepInspectionByRegion=Object.create(null);
  function formatDeepInspectionStatus(region,result){
    const name=regionName[region]||region;
    if(result.status==="complete")return name+" 保存済み · "+result.checkedFiles+"/"+result.expectedFiles+"件のサイズ確認済み";
    const details=[];
    if(result.mismatchCount)details.push("サイズ不一致 "+result.mismatchCount+"件");
    if(result.missingCount)details.push("不足 "+result.missingCount+"件");
    if(result.unverifiableCount)details.push("サイズ未確認 "+result.unverifiableCount+"件");
    if(!details.length)details.push("一部の保存記録に不整合");
    return name+" 一部のみ保存（"+details.join("・")+"）· 再ダウンロードが必要";
  }
  $("downloadRegion").addEventListener("click",()=>{delete lastDeepInspectionByRegion[selectedRegion()];},true);
  $("deleteRegion").addEventListener("click",()=>{delete lastDeepInspectionByRegion[selectedRegion()];},true);
  async function runStoredDataDeepInspection(){
    const start=$("inspectStoredDataBtn");
    const cancel=$("cancelStoredDataInspectionBtn");
    const progress=$("storedDataInspectProgress");
    const message=$("storedDataInspectStatus");
    if(!start||!cancel||!progress||!message||storedDataInspectionController)return;
    const region=selectedRegion();
    const controller=new AbortController();
    storedDataInspectionController=controller;
    const downloadButton=$("downloadRegion");
    const deleteButton=$("deleteRegion");
    const wasDownloadDisabled=!!(downloadButton&&downloadButton.disabled);
    const wasDeleteDisabled=!!(deleteButton&&deleteButton.disabled);
    if(downloadButton)downloadButton.disabled=true;
    if(deleteButton)deleteButton.disabled=true;
    start.disabled=true;
    cancel.hidden=false;
    cancel.disabled=false;
    progress.hidden=false;
    progress.max=1;
    progress.value=0;
    message.textContent="保存データを詳しく検査しています…";
    try{
      const result=await NaviDataManager.inspectInstalledDeep(region,{
        signal:controller.signal,
        onProgress(value){
          const total=Number.isSafeInteger(value.totalFiles)?value.totalFiles:0;
          const checked=Number.isSafeInteger(value.checkedFiles)?value.checkedFiles:0;
          progress.max=Math.max(1,total);
          progress.value=Math.min(checked,progress.max);
          message.textContent="保存データを検査中 · "+checked+"/"+total+"件";
        }
      });
      if(result.cancelled){
        message.textContent="詳細検査を中断しました · "+result.checkedFiles+"/"+result.expectedFiles+"件を確認";
        return;
      }
      lastDeepInspectionByRegion[region]=result;
      if(result.status==="complete"){
        $("downloadStatus").textContent=(regionName[region]||region)+" 保存済み · "+result.checkedFiles+"/"+result.expectedFiles+"件のサイズ確認済み";
        message.textContent="詳細検査完了 · サイズ不一致なし";
      }else{
        const details=[];
        if(result.mismatchCount)details.push("サイズ不一致 "+result.mismatchCount+"件");
        if(result.missingCount)details.push("不足 "+result.missingCount+"件");
        if(result.unverifiableCount)details.push("サイズ未確認 "+result.unverifiableCount+"件");
        if(!details.length)details.push("一部の保存記録に不整合");
        $("downloadStatus").textContent=(regionName[region]||region)+" 一部のみ保存（"+details.join("・")+"）· 再ダウンロードが必要";
        message.textContent="詳細検査完了 · "+details.join("・")+"。設定から地域データを再ダウンロードしてください";
      }
    }catch(error){
      if(error&&error.name==="AbortError"){
        message.textContent="詳細検査を中断しました";
      }else{
        message.textContent="詳細検査に失敗しました。保存データは変更していません";
      }
    }finally{
      storedDataInspectionController=null;
      start.disabled=false;
      cancel.hidden=true;
      cancel.disabled=true;
      progress.hidden=true;
      if(downloadButton)downloadButton.disabled=wasDownloadDisabled;
      if(deleteButton)deleteButton.disabled=wasDeleteDisabled;
      refreshInstalledStatus();
    }
  }
'''

OLD_STATUS_HTML='''<div id="downloadStatus" class="download-status" role="status">地域データの保存状態を確認中…</div>'''
NEW_STATUS_HTML=OLD_STATUS_HTML+'''
<div class="stored-data-inspection">
  <button id="inspectStoredDataBtn" type="button">保存データを詳しく検査</button>
  <button id="cancelStoredDataInspectionBtn" type="button" hidden disabled>検査を中断</button>
  <progress id="storedDataInspectProgress" max="1" value="0" hidden></progress>
  <p id="storedDataInspectStatus" role="status" aria-live="polite">サイズの詳細検査は、このボタンを押したときだけ実行します。</p>
</div>'''

def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count=source.count(old)
    if count!=1:
        raise ValueError(f"{label}: expected one exact anchor, found {count}")
    return source.replace(old,new,1)

def patch_data_manager(source: str) -> str:
    if "async function inspectInstalledDeep(region,options={})" in source:
        required=("storedByteLength(stored)","stored=null","inspectionAssetPriority(meta&&meta.name)",
                  "async function readInspectionValue(storageKey,signal)")
        missing=[item for item in required if item not in source]
        if missing:raise ValueError("deep inspection API is incomplete: "+", ".join(missing))
    else:
        source=replace_once(source,"  async function installed(region){",DEEP_HELPER+"\\n  async function installed(region){",
                            "deep inspection insertion")
    source=replace_once(source,
        "inspectInstalled,getAsset",
        "inspectInstalled,inspectInstalledDeep,getAsset",
        "export deep inspection API")
    if "inspectInstalled,inspectInstalledDeep,getAsset" not in source:
        raise ValueError("deep inspection API export missing")
    return source

def patch_app(source: str) -> str:
    if "async function runStoredDataDeepInspection()" in source:
        required=("NaviDataManager.inspectInstalledDeep(region", "cancel.hidden=false",
                  "詳細検査完了", "storedDataInspectionController=null")
        missing=[item for item in required if item not in source]
        if missing:raise ValueError("deep inspection UI is incomplete: "+", ".join(missing))
        return source
    anchor="  function formatInstalledStatus(region,inspection){"
    if source.count(anchor)!=1:
        raise ValueError("expected one installed-status formatter anchor")
    block=APP_HELPER+"""
  $("inspectStoredDataBtn").addEventListener("click",runStoredDataDeepInspection);
  $("cancelStoredDataInspectionBtn").addEventListener("click",()=>{
    if(storedDataInspectionController)storedDataInspectionController.abort();
  });

"""
    source=source.replace(anchor,block+anchor,1)
    const statusAnchor="const message=formatInstalledStatus(region,inspection);"
    if(source.count(statusAnchor)!=1):
        raise ValueError("expected one installed-status message selection")
    statusReplacement="""const deep=lastDeepInspectionByRegion[region];
      const message=deep&&deep.version===inspection.version
        ?formatDeepInspectionStatus(region,deep)
        :formatInstalledStatus(region,inspection);"""
    source=source.replace(statusAnchor,statusReplacement,1)
    return source

def patch_index(source: str) -> str:
    return replace_once(source,OLD_STATUS_HTML,NEW_STATUS_HTML,"detailed inspection controls")

def write_atomic(path: Path, content: str) -> None:
    mode=stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    fd,tmp=tempfile.mkstemp(prefix=path.name+".",suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8",newline="") as stream:stream.write(content)
        os.chmod(tmp,mode);os.replace(tmp,path)
    except Exception:
        try:os.unlink(tmp)
        except OSError:pass
        raise

def patch_dir(root: Path) -> bool:
    targets={
        "js/data-manager.js":(root/"js/data-manager.js",patch_data_manager),
        "js/app.js":(root/"js/app.js",patch_app),
        "index.html":(root/"index.html",patch_index)
    }
    updates={}
    for label,(path,transform) in targets.items():
        if not path.is_file():raise FileNotFoundError("Missing "+label)
        before=path.read_text(encoding="utf-8")
        updates[path]=(before,transform(before))
    changed=any(before!=after for before,after in updates.values())
    for path,(before,after) in updates.items():
        if before!=after:write_atomic(path,after)
    return changed

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir",required=True,type=Path)
    args=parser.parse_args()
    changed=patch_dir(args.app_dir)
    print("Installed asset deep size inspection "+("applied" if changed else "already applied"))

if __name__=="__main__":main()
