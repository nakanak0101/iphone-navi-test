#!/usr/bin/env python3
"""Verify every locally installed regional asset before reporting a region as complete."""
from __future__ import annotations
import argparse, os, stat, tempfile
from pathlib import Path

OLD_INSTALLED = """  async function installed(region){
    const db=await openDB();
    return new Promise((resolve,reject)=>{
      const req=db.transaction(STORE).objectStore(STORE).get("region:"+region+":manifest");
      req.onsuccess=()=>resolve(req.result||null);req.onerror=()=>reject(req.error);
    });
  }"""

NEW_INSTALLED = r'''  async function readManifest(region){
    if(!REGION_KEYS.includes(region))throw new Error("未対応の地域です");
    const db=await openDB();
    return new Promise((resolve,reject)=>{
      const req=db.transaction(STORE).objectStore(STORE).get("region:"+region+":manifest");
      req.onsuccess=()=>resolve(req.result||null);
      req.onerror=()=>reject(req.error);
    });
  }

  async function inspectInstalled(region){
    const manifest=await readManifest(region);
    if(!manifest)return {status:"missing",region,version:null,expectedFiles:0,presentFiles:0,missingCount:0,manifest:null};
    const files=Array.isArray(manifest.files)?manifest.files:[];
    const assets=manifest.assets&&typeof manifest.assets==="object"?manifest.assets:{};
    const values=Object.values(assets);
    const unique=new Set(files);
    const structureValid=manifest.region===region&&typeof manifest.version==="string"&&!!manifest.version&&
      files.length>0&&unique.size===files.length&&files.every(key=>typeof key==="string"&&key.length>0)&&
      values.length===files.length&&values.every(key=>unique.has(key))&&new Set(values).size===values.length;
    if(!structureValid){
      return {status:"partial",region,version:manifest.version||null,expectedFiles:files.length,
        presentFiles:0,missingCount:Math.max(1,files.length),manifest};
    }

    const db=await openDB();
    return await new Promise((resolve,reject)=>{
      const tx=db.transaction(STORE);
      const store=tx.objectStore(STORE);
      let presentFiles=0,missingFiles=0,finished=false;
      const finish=()=>{
        if(finished)return;
        finished=true;
        const missingCount=Math.max(0,files.length-presentFiles);
        resolve({
          status:missingCount===0&&missingFiles===0?"complete":"partial",
          region,version:manifest.version,expectedFiles:files.length,presentFiles,
          missingCount:Math.max(missingCount,missingFiles),manifest
        });
      };
      for(const key of files){
        let dataDone=false,metaDone=false,chunkPending=0,valid=true,settled=false;
        let dataValue=null,metaValue=null;
        const finalize=()=>{
          if(settled||!dataDone||!metaDone||chunkPending!==0)return;
          if(metaValue&&metaValue.kind==="pmtiles-chunks"){
            if(!dataValue||dataValue.kind!=="pmtiles-chunks")valid=false;
          }else if(dataValue&&dataValue.kind==="pmtiles-chunks"){
            valid=false;
          }else if(dataValue&&metaValue){
            const size=Number(dataValue.size);
            if(Number.isSafeInteger(metaValue.bytes)&&metaValue.bytes!==size)valid=false;
            if(metaValue.sha256!=null&&!/^[a-f0-9]{64}$/i.test(metaValue.sha256))valid=false;
          }
          if(dataValue&&dataValue.kind==="pmtiles-chunks"){
            if(dataValue.region!==region||dataValue.version!==manifest.version||
                typeof dataValue.name!=="string"||dataValue.name!==metaValue?.name||
                !Array.isArray(dataValue.sha256Chunks)||
                dataValue.sha256Chunks.some(hash=>typeof hash!=="string"||! /^[a-f0-9]{64}$/i.test(hash)))valid=false;
          }
          settled=true;
          if(valid)presentFiles++;else missingFiles++;
        };
        const dataRequest=store.get(key);
        const metaRequest=store.get(key+":meta");
        dataRequest.onsuccess=()=>{
          dataDone=true;
          const value=dataRequest.result;
          dataValue=value||null;
          if(!value){valid=false;finalize();return;}
          if(value.kind==="pmtiles-chunks"){
            const bytes=Number(value.bytes),chunkBytes=Number(value.chunkBytes),chunkCount=Number(value.chunkCount);
            if(!Number.isSafeInteger(bytes)||bytes<=0||!Number.isSafeInteger(chunkBytes)||chunkBytes<=0||
                !Number.isSafeInteger(chunkCount)||chunkCount!==Math.ceil(bytes/chunkBytes)||
                value.storedBytes!==bytes||!Array.isArray(value.sha256Chunks)||
                value.sha256Chunks.length!==chunkCount){
              valid=false;
              finalize();
              return;
            }
            for(let index=0;index<chunkCount;index++){
              chunkPending++;
              const chunkIndex=index;
              const chunkRequest=store.get(key+":chunk:"+chunkIndex);
              chunkRequest.onsuccess=()=>{
                const chunk=chunkRequest.result;
                const size=chunk&&Number.isSafeInteger(chunk.byteLength)?chunk.byteLength:
                  (chunk&&Number.isSafeInteger(chunk.size)?chunk.size:-1);
                const expected=Math.min(chunkBytes,bytes-chunkIndex*chunkBytes);
                if(size!==expected)valid=false;
                chunkPending--;
                finalize();
              };
              chunkRequest.onerror=()=>{valid=false;chunkPending--;finalize();};
            }
          }else{
            const size=Number(value.size);
            if(!Number.isFinite(size)||size<=0||typeof value.slice!=="function")valid=false;
          }
          finalize();
        };
        dataRequest.onerror=()=>{dataDone=true;dataValue=null;valid=false;finalize();};
        metaRequest.onsuccess=()=>{
          metaDone=true;
          metaValue=metaRequest.result||null;
          if(!metaValue||metaValue.region!==region||metaValue.version!==manifest.version||
              typeof metaValue.name!=="string"||!metaValue.name)valid=false;
          finalize();
        };
        metaRequest.onerror=()=>{metaDone=true;metaValue=null;valid=false;finalize();};
      }
      tx.oncomplete=finish;
      tx.onerror=()=>reject(tx.error||new Error("保存状態の確認に失敗しました"));
      tx.onabort=()=>reject(tx.error||new Error("保存状態の確認が中断されました"));
    });
  }

  async function installed(region){
    const inspection=await inspectInstalled(region);
    return inspection.status==="complete"?inspection.manifest:null;
  }'''

def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:return source
    count=source.count(old)
    if count!=1:raise ValueError(f"{label}: expected one exact anchor, found {count}")
    return source.replace(old,new,1)

def patch_data_manager(source: str) -> str:
    if "async function inspectInstalled(region)" not in source:
        source=replace_once(source,OLD_INSTALLED,NEW_INSTALLED,"installed inspection")
    else:
        required=("async function readManifest(region)","async function inspectInstalled(region)",
                  'status==="complete"?inspection.manifest:null')
        missing=[item for item in required if item not in source]
        if missing:raise ValueError("Existing installed inspection is incomplete: "+", ".join(missing))
    source=replace_once(source,
        "previousManifest=await installed(region);",
        "previousManifest=await readManifest(region);",
        "preserve cleanup of prior partial manifest")
    source=replace_once(source,
        "const manifest=await installed(region);\n      for(const key of manifest?.files||[])referenced.add(key);",
        "const manifest=await readManifest(region);\n      for(const key of manifest?.files||[])referenced.add(key);",
        "keep partial manifest referenced during stage cleanup")
    source=replace_once(source,
        "await putAsset(key,blob,{name:file.name,type:file.type||blob.type,region,version:pkg.version});",
        "await putAsset(key,blob,{name:file.name,type:file.type||blob.type,region,version:pkg.version,bytes:file.bytes,sha256:file.sha256||null});",
        "record expected blob byte count and source hash")
    source=replace_once(source,
        '    const manifest=await installed(region);\n    if(manifest?.files)await deleteKeys(manifest.files);',
        '    const manifest=await readManifest(region);\n    if(manifest?.files)await deleteKeys(manifest.files);',
        "remove partial installed assets")
    source=replace_once(source,
        "return {download,cancel,remove,installed,getAsset,getPMTilesSource,storageEstimate,formatBytes,getCatalog};",
        "return {download,cancel,remove,installed,inspectInstalled,getAsset,getPMTilesSource,storageEstimate,formatBytes,getCatalog};",
        "export inspectInstalled API")
    required=('status:"missing"','?"complete":"partial"','status:"partial"',
        'key+":chunk:"+chunkIndex','previousManifest=await readManifest(region);',
        'const manifest=await readManifest(region);','inspectInstalled,getAsset')
    missing=[item for item in required if item not in source]
    if missing:raise ValueError("Data manager installed verification patch incomplete: "+", ".join(missing))
    return source

APP_STATUS_HELPER = r'''  let installedStatusRevision=0;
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
  }
'''

def patch_app(source: str) -> str:
    if "async function refreshInstalledStatus()" not in source:
        source=replace_once(source,
            """  const selectedRegion=()=>document.querySelector('input[name="region"]:checked')?.value||"chiba";""",
            """  const selectedRegion=()=>document.querySelector('input[name="region"]:checked')?.value||"chiba";
"""+APP_STATUS_HELPER,
            "insert installed status refresh")
    source=replace_once(source,
        '$("settingsBtn").addEventListener("click",()=>$("settingsDialog").showModal());',
        '$("settingsBtn").addEventListener("click",()=>{refreshInstalledStatus();$("settingsDialog").showModal()});',
        "refresh installed state when settings opens")
    old_radio_start='''  document.querySelectorAll('input[name="region"]').forEach(el=>el.addEventListener("change",async()=>{'''
    new_radio='''  document.querySelectorAll('input[name="region"]').forEach(el=>el.addEventListener("change",refreshInstalledStatus));'''
    if new_radio not in source:
        start_count=source.count(old_radio_start)
        if start_count!=1:raise ValueError("region status event: expected one start anchor")
        end_marker="  }));"
        start=source.index(old_radio_start)
        end=source.index(end_marker,start)
        source=source[:start]+new_radio+source[end+len(end_marker):]
    source=replace_once(source,
        '    }finally{btn.disabled=false;$("cancelDownload").disabled=true;refreshStorage()}',
        '    }finally{btn.disabled=false;$("cancelDownload").disabled=true;refreshStorage();refreshInstalledStatus()}',
        "refresh complete asset status after download")
    source=replace_once(source,
        """    refreshStorage();
  });
  document.querySelectorAll('input[name="region"]')""",
        """    refreshStorage();refreshInstalledStatus();
  });
  document.querySelectorAll('input[name="region"]')""",
        "refresh complete asset status after delete")
    source=replace_once(source,
        '  refreshStorage();\n  $("closeSettings")',
        '  refreshStorage();\n  refreshInstalledStatus();\n  $("closeSettings")',
        "initial installed state check")
    if "button&&button.disabled" not in source or "一部のみ保存" not in source:
        raise ValueError("App installed status UI patch incomplete")
    return source

def patch_index(source: str) -> str:
    return replace_once(source,
        'id="downloadStatus" class="download-status" role="status">地域データはまだ保存されていません。</div>',
        'id="downloadStatus" class="download-status" role="status">地域データの保存状態を確認中…</div>',
        "replace fixed false download status")

def write_atomic(path: Path, content: str) -> None:
    mode=stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    fd,temp=tempfile.mkstemp(prefix=path.name+".",suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8",newline="") as stream:stream.write(content)
        os.chmod(temp,mode);os.replace(temp,path)
    except Exception:
        try:os.unlink(temp)
        except OSError:pass
        raise

def patch_app_dir(root: Path) -> bool:
    targets={
        "js/data-manager.js":(patch_data_manager,root/"js/data-manager.js"),
        "js/app.js":(patch_app,root/"js/app.js"),
        "index.html":(patch_index,root/"index.html")
    }
    updated={}
    for label,(transform,path) in targets.items():
        if not path.is_file():raise FileNotFoundError("Missing "+label)
        before=path.read_text(encoding="utf-8")
        after=transform(before)
        updated[path]=(before,after)
    changed=any(before!=after for before,after in updated.values())
    for path,(before,after) in updated.items():
        if before!=after:write_atomic(path,after)
    return changed

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir",required=True,type=Path)
    args=parser.parse_args()
    changed=patch_app_dir(args.app_dir)
    print("Installed asset integrity status patch "+("applied" if changed else "already applied"))

if __name__=="__main__":
    main()
