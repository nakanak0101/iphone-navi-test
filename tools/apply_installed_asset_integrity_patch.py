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
        let keyDone=false,metaDone=false,recordDone=true,chunkPending=0,valid=true,settled=false;
        let keyExists=false,metaValue=null,recordValue=null;
        const finalize=()=>{
          if(settled||!keyDone||!metaDone||!recordDone||chunkPending!==0)return;
          if(!keyExists||!metaValue)valid=false;
          if(metaValue&&metaValue.region!==region)valid=false;
          if(metaValue&&metaValue.version!==manifest.version)valid=false;
          if(metaValue&&(typeof metaValue.name!=="string"||!metaValue.name))valid=false;

          if(metaValue&&metaValue.kind==="pmtiles-chunks"){
            const bytes=Number(recordValue&&recordValue.bytes);
            const chunkBytes=Number(recordValue&&recordValue.chunkBytes);
            const chunkCount=Number(recordValue&&recordValue.chunkCount);
            if(!recordValue||recordValue.kind!=="pmtiles-chunks"||
                recordValue.region!==region||recordValue.version!==manifest.version||
                typeof recordValue.name!=="string"||recordValue.name!==metaValue.name||
                !Number.isSafeInteger(bytes)||bytes<=0||
                !Number.isSafeInteger(chunkBytes)||chunkBytes<65536||chunkBytes>16777216||
                !Number.isSafeInteger(chunkCount)||chunkCount!==Math.ceil(bytes/chunkBytes)||
                recordValue.storedBytes!==bytes||
                !Array.isArray(recordValue.sha256Chunks)||recordValue.sha256Chunks.length!==chunkCount||
                recordValue.sha256Chunks.some(hash=>typeof hash!=="string"||! /^[a-f0-9]{64}$/i.test(hash)))valid=false;
          }else if(metaValue&&recordValue&&recordValue.kind==="pmtiles-chunks"){
            valid=false;
          }else if(metaValue){
            if(metaValue.bytes!=null&&(!Number.isSafeInteger(metaValue.bytes)||metaValue.bytes<=0))valid=false;
            if(metaValue.sha256!=null&&!/^[a-f0-9]{64}$/i.test(metaValue.sha256))valid=false;
          }
          settled=true;
          if(valid)presentFiles++;else missingFiles++;
        };

        // getKey() confirms presence without cloning a potentially large Blob or Uint8Array.
        const keyRequest=store.getKey(key);
        const metaRequest=store.get(key+":meta");
        keyRequest.onsuccess=()=>{
          keyDone=true;
          keyExists=keyRequest.result!==undefined;
          finalize();
        };
        keyRequest.onerror=()=>{keyDone=true;keyExists=false;valid=false;finalize();};
        metaRequest.onsuccess=()=>{
          metaDone=true;
          metaValue=metaRequest.result||null;
          if(metaValue&&metaValue.kind==="pmtiles-chunks"){
            // The record at key is a small PMTiles index, not a tile payload.
            recordDone=false;
            const recordRequest=store.get(key);
            recordRequest.onsuccess=()=>{
              recordValue=recordRequest.result||null;
              recordDone=true;
              const count=Number(recordValue&&recordValue.chunkCount);
              const bytes=Number(recordValue&&recordValue.bytes);
              const chunkBytes=Number(recordValue&&recordValue.chunkBytes);
              const expectedCount=Number.isSafeInteger(bytes)&&bytes>0&&
                Number.isSafeInteger(chunkBytes)&&chunkBytes>=65536&&chunkBytes<=16777216
                ?Math.ceil(bytes/chunkBytes):0;
              if(recordValue&&recordValue.kind==="pmtiles-chunks"&&
                  recordValue.region===region&&recordValue.version===manifest.version&&
                  recordValue.name===metaValue?.name&&recordValue.storedBytes===bytes&&
                  Number.isSafeInteger(count)&&count>0&&count===expectedCount&&count<=100000&&
                  Array.isArray(recordValue.sha256Chunks)&&recordValue.sha256Chunks.length===count&&
                  recordValue.sha256Chunks.every(hash=>typeof hash==="string"&&/^[a-f0-9]{64}$/i.test(hash))){
                for(let index=0;index<count;index++){
                  chunkPending++;
                  const chunkKey=key+":chunk:"+index;
                  const chunkRequest=store.getKey(chunkKey);
                  chunkRequest.onsuccess=()=>{
                    if(chunkRequest.result===undefined)valid=false;
                    chunkPending--;
                    finalize();
                  };
                  chunkRequest.onerror=()=>{valid=false;chunkPending--;finalize();};
                }
              }else{
                valid=false;
              }
              finalize();
            };
            recordRequest.onerror=()=>{recordDone=true;recordValue=null;valid=false;finalize();};
          }else{
            // Normal assets are checked by key and lightweight metadata only.
            // Existing Blob bytes remain on disk and are not materialized here.
            recordDone=true;
            finalize();
          }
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

PMTILES_PREFLIGHT_HELPER = r'''  async function verifyStoredPMTiles(region,storageKey,record){
    if(!record)return false;
    if(typeof Blob!=="undefined"&&record instanceof Blob){
      const legacyMeta=await getStoredValue(storageKey+":meta");
      return !!legacyMeta&&legacyMeta.region===region&&typeof legacyMeta.version==="string"&&
        typeof legacyMeta.name==="string"&&!!legacyMeta.name;
    }
    if(record.kind!=="pmtiles-chunks")return false;
    const meta=await getStoredValue(storageKey+":meta");
    const bytes=Number(record.bytes),chunkBytes=Number(record.chunkBytes),chunkCount=Number(record.chunkCount);
    if(record.region!==region||!record.version||typeof record.name!=="string"||!record.name||
        !meta||meta.kind!=="pmtiles-chunks"||meta.region!==region||
        meta.version!==record.version||meta.name!==record.name||
        !Number.isSafeInteger(bytes)||bytes<=0||
        !Number.isSafeInteger(chunkBytes)||chunkBytes<65536||chunkBytes>16777216||
        !Number.isSafeInteger(chunkCount)||chunkCount!==Math.ceil(bytes/chunkBytes)||chunkCount>100000||
        record.storedBytes!==bytes||!Array.isArray(record.sha256Chunks)||
        record.sha256Chunks.length!==chunkCount||
        record.sha256Chunks.some(hash=>typeof hash!=="string"||! /^[a-f0-9]{64}$/i.test(hash)))return false;
    const db=await openDB();
    return await new Promise((resolve,reject)=>{
      const tx=db.transaction(STORE),store=tx.objectStore(STORE);
      let pending=chunkCount,valid=true,finished=false;
      const finish=()=>{
        if(finished||pending!==0)return;
        finished=true;
        resolve(valid);
      };
      for(let index=0;index<chunkCount;index++){
        const request=store.getKey(storageKey+":chunk:"+index);
        request.onsuccess=()=>{
          if(request.result===undefined)valid=false;
          pending--;
          finish();
        };
        request.onerror=()=>{valid=false;pending--;finish();};
      }
      tx.onerror=()=>reject(tx.error||new Error("PMTiles保存状態の確認に失敗しました"));
      tx.onabort=()=>reject(tx.error||new Error("PMTiles保存状態の確認が中断されました"));
    });
  }
'''

OLD_PM_GETTER = '''  async function getPMTilesSource(region,key){
    if(!REGION_KEYS.includes(region))throw new Error("未対応の地域です");
    const manifest=await installed(region);
    const storageKey=manifest?.assets?.[key]||("region:"+region+":"+key);
    const record=await getStoredValue(storageKey);
    return createPMTilesSourceFromRecord(region,storageKey,record);
  }'''

NEW_PM_GETTER = '''  async function getPMTilesSource(region,key){
    if(!REGION_KEYS.includes(region))throw new Error("未対応の地域です");
    // Map tiles remain usable even when another regional asset (e.g. routing JSON) is partial.
    const manifest=await readManifest(region);
    const storageKey=manifest?.assets?.[key]||("region:"+region+":"+key);
    const record=await getStoredValue(storageKey);
    if(!await verifyStoredPMTiles(region,storageKey,record))return null;
    return createPMTilesSourceFromRecord(region,storageKey,record);
  }'''

DEEP_INSPECT_HELPER = r'''  async function readStoredAssetSize(storageKey,signal){
    throwIfAborted(signal);
    const db=await openDB();
    return await new Promise((resolve,reject)=>{
      const tx=db.transaction(STORE),store=tx.objectStore(STORE);
      let exists=false,actualBytes=null,chunked=false,storedBytes=null,chunkBytes=null,chunkCount=null,metaBytes=null,metaName="",metaKind="",settled=false;
      const cleanup=()=>{if(signal)signal.removeEventListener("abort",abortTransaction);};
      const abortTransaction=()=>{try{tx.abort();}catch(_){}};
      if(signal){
        if(signal.aborted){reject(new DOMException("検査を中止しました","AbortError"));return;}
        signal.addEventListener("abort",abortTransaction,{once:true});
      }
      const assetRequest=store.get(storageKey);
      const metaRequest=store.get(storageKey+":meta");
      assetRequest.onsuccess=()=>{
        const stored=assetRequest.result;
        exists=stored!==undefined&&stored!==null;
        if(stored&&stored.kind==="pmtiles-chunks"){
          chunked=true;
          actualBytes=Number.isSafeInteger(stored.bytes)?stored.bytes:null;
          storedBytes=Number.isSafeInteger(stored.storedBytes)?stored.storedBytes:null;
          chunkBytes=Number.isSafeInteger(stored.chunkBytes)?stored.chunkBytes:null;
          chunkCount=Number.isSafeInteger(stored.chunkCount)?stored.chunkCount:null;
        }else if(stored&&Number.isSafeInteger(stored.size)){
          actualBytes=stored.size;
        }else if(stored instanceof ArrayBuffer){
          actualBytes=stored.byteLength;
        }else if(ArrayBuffer.isView(stored)){
          actualBytes=stored.byteLength;
        }
      };
      metaRequest.onsuccess=()=>{
        const meta=metaRequest.result;
        if(meta&&typeof meta==="object"){
          metaBytes=Number.isSafeInteger(meta.bytes)?meta.bytes:null;
          metaName=typeof meta.name==="string"?meta.name:"";
          metaKind=typeof meta.kind==="string"?meta.kind:"";
        }
      };
      assetRequest.onerror=()=>{try{tx.abort();}catch(_){}};
      metaRequest.onerror=()=>{try{tx.abort();}catch(_){}};
      tx.oncomplete=()=>{
        if(settled)return;
        settled=true;cleanup();
        resolve({exists,actualBytes,chunked,storedBytes,chunkBytes,chunkCount,metaBytes,metaName,metaKind});
      };
      tx.onerror=()=>{
        if(settled)return;
        settled=true;cleanup();
        reject(tx.error||new Error("保存データの読み込みに失敗しました"));
      };
      tx.onabort=()=>{
        if(settled)return;
        settled=true;cleanup();
        if(signal&&signal.aborted)reject(new DOMException("検査を中止しました","AbortError"));
        else reject(tx.error||new Error("保存データの読み込みが中断されました"));
      };
    });
  }

  async function verifyStoredAssetSizes(region,options={}){
    if(!REGION_KEYS.includes(region))throw new Error("未対応の地域です");
    const signal=options.signal||null;
    const onProgress=typeof options.onProgress==="function"?options.onProgress:()=>{};
    throwIfAborted(signal);
    const inspection=await inspectInstalled(region);
    if(!inspection||!inspection.manifest){
      return {status:inspection&&inspection.status==="partial"?"partial":"missing",
        checkedCount:0,verifiedCount:0,mismatchCount:0,unverifiableCount:0,mismatches:[]};
    }
    const manifest=inspection.manifest;
    const assets=manifest.assets&&typeof manifest.assets==="object"?manifest.assets:{};
    const keyForStorage=new Map(Object.entries(assets).map(([assetKey,storageKey])=>[storageKey,assetKey]));
    const catalog=await getCatalog().catch(()=>null);
    const catalogRegion=catalog&&catalog.regions?catalog.regions[region]:null;
    const catalogFiles=Array.isArray(catalogRegion&&catalogRegion.files)?catalogRegion.files:[];
    const catalogByKey=new Map(catalogFiles.filter(file=>file&&typeof file.key==="string").map(file=>[file.key,file]));
    const catalogVersionMatches=!!catalogRegion&&catalogRegion.version===manifest.version;
    const mismatches=[];
    let checkedCount=0,verifiedCount=0,unverifiableCount=0;
    const files=Array.isArray(manifest.files)?manifest.files:[];
    for(let index=0;index<files.length;index++){
      throwIfAborted(signal);
      const storageKey=files[index];
      const assetKey=keyForStorage.get(storageKey);
      const catalogFile=assetKey?catalogByKey.get(assetKey):null;
      const displayName=catalogFile&&typeof catalogFile.name==="string"
        ?catalogFile.name:("保存データ "+(index+1));
      onProgress({index:index+1,total:files.length,name:displayName,phase:"checking"});
      throwIfAborted(signal);
      const stored=await readStoredAssetSize(storageKey,signal);
      checkedCount++;
      const catalogBytes=catalogVersionMatches&&catalogFile&&Number.isSafeInteger(catalogFile.bytes)
        ?catalogFile.bytes:null;
      const expectedBytes=stored.metaBytes!==null?stored.metaBytes:catalogBytes;
      let reason=null;
      if(!stored.exists){
        reason="missing";
      }else if(stored.chunked){
        const indexValid=stored.actualBytes!==null&&stored.storedBytes===stored.actualBytes&&
          Number.isSafeInteger(stored.chunkBytes)&&stored.chunkBytes>=65536&&stored.chunkBytes<=16777216&&
          Number.isSafeInteger(stored.chunkCount)&&stored.chunkCount===Math.ceil(stored.actualBytes/stored.chunkBytes);
        if(!indexValid)reason="pmtiles-index-mismatch";
        else if(expectedBytes!==null&&stored.actualBytes!==expectedBytes)reason="size-mismatch";
      }else if(expectedBytes===null){
        unverifiableCount++;
        onProgress({index:index+1,total:files.length,name:displayName,phase:"unverifiable"});
        continue;
      }else if(stored.actualBytes===null||stored.actualBytes!==expectedBytes){
        reason="size-mismatch";
      }else if(stored.metaBytes!==null&&catalogBytes!==null&&stored.metaBytes!==catalogBytes){
        reason="metadata-mismatch";
      }
      if(reason)mismatches.push({name:displayName,reason,expectedBytes,actualBytes:stored.actualBytes});
      else verifiedCount++;
      onProgress({index:index+1,total:files.length,name:displayName,phase:reason?"mismatch":"verified"});
    }
    return {status:mismatches.length?"mismatch":unverifiableCount?"unverifiable":"complete",
      checkedCount,verifiedCount,mismatchCount:mismatches.length,unverifiableCount,mismatches};
  }
'''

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
        OLD_PM_GETTER,
        PMTILES_PREFLIGHT_HELPER+NEW_PM_GETTER,
        "keep PMTiles map usable with partial regional data")
    source=replace_once(source,
        "return {download,cancel,remove,installed,getAsset,getPMTilesSource,storageEstimate,formatBytes,getCatalog};",
        "return {download,cancel,remove,installed,inspectInstalled,getAsset,getPMTilesSource,storageEstimate,formatBytes,getCatalog};",
        "export inspectInstalled API")
    if "async function verifyStoredAssetSizes(region,options={})" not in source:
        source=replace_once(source,
            "  async function installed(region){",
            DEEP_INSPECT_HELPER+"  async function installed(region){",
            "add user-invoked sequential stored-size inspection")
    source=replace_once(source,
        "return {download,cancel,remove,installed,inspectInstalled,getAsset,getPMTilesSource,storageEstimate,formatBytes,getCatalog};",
        "return {download,cancel,remove,installed,inspectInstalled,verifyStoredAssetSizes,getAsset,getPMTilesSource,storageEstimate,formatBytes,getCatalog};",
        "export detailed stored-size inspection API")
    required=('status:"missing"','?"complete":"partial"','status:"partial"',
        'store.getKey(chunkKey)','const keyRequest=store.getKey(key)','async function verifyStoredPMTiles(region,storageKey,record)', 'const manifest=await readManifest(region);','previousManifest=await readManifest(region);',
        'const manifest=await readManifest(region);','inspectInstalled,getAsset',
        'async function readStoredAssetSize(storageKey,signal)','async function verifyStoredAssetSizes(region,options={})','verifyStoredAssetSizes,getAsset')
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
      const valid=inspection&&typeof inspection==="object"&&
        ["complete","partial","missing"].includes(inspection.status)&&
        Number.isSafeInteger(inspection.expectedFiles)&&inspection.expectedFiles>=0&&
        Number.isSafeInteger(inspection.presentFiles)&&inspection.presentFiles>=0&&
        inspection.presentFiles<=inspection.expectedFiles&&
        Number.isSafeInteger(inspection.missingCount)&&inspection.missingCount>=0&&
        (inspection.status!=="complete"||(inspection.expectedFiles>0&&
          inspection.presentFiles===inspection.expectedFiles&&inspection.missingCount===0&&
          typeof inspection.version==="string"))&&
        (inspection.status!=="partial"||inspection.missingCount>0)&&
        (inspection.status!=="missing"||inspection.expectedFiles===0);
      if(!valid)throw new Error("invalid inspection result");
      if(revision!==installedStatusRevision||(button&&button.disabled)||region!==selectedRegion())return;
      const name=regionName[region]||region;
      if(inspection.status==="complete"){
        $("downloadStatus").textContent=name+" 保存済み · "+inspection.presentFiles+"/"+inspection.expectedFiles+"件の保存記録を確認 · "+inspection.version;
      }else if(inspection.status==="partial"){
        $("downloadStatus").textContent=name+" 一部のみ保存（"+inspection.presentFiles+"/"+inspection.expectedFiles+"件の保存記録を確認）· 詳細検査または再ダウンロードが必要";
      }else{
        $("downloadStatus").textContent=name+" は未保存です";
      }
    }catch(_){
      if(revision===installedStatusRevision&&!(button&&button.disabled))
        $("downloadStatus").textContent="保存状態を確認できません（内部エラー）";
    }
  }

  $("openSettingsFromSafeMode").addEventListener("click",()=>{
    refreshInstalledStatus();
    $("settingsDialog").showModal();
  });

  let storedDataInspectController=null;
  $("inspectStoredData").addEventListener("click",async()=>{
    if(storedDataInspectController)return;
    const region=selectedRegion();
    const controller=new AbortController();
    storedDataInspectController=controller;
    const inspectButton=$("inspectStoredData");
    const cancelButton=$("cancelStoredDataInspect");
    const progressNode=$("storedDataInspectProgress");
    const downloadButton=$("downloadRegion");
    const deleteButton=$("deleteRegion");
    const regionInputs=Array.from(document.querySelectorAll('input[name="region"]'));
    inspectButton.disabled=true;
    cancelButton.hidden=false;
    cancelButton.disabled=false;
    downloadButton.disabled=true;
    deleteButton.disabled=true;
    regionInputs.forEach(input=>input.disabled=true);
    progressNode.hidden=false;
    progressNode.textContent="詳しい検査を準備しています…";
    try{
      const result=await NaviDataManager.verifyStoredAssetSizes(region,{
        signal:controller.signal,
        onProgress(progress){
          progressNode.textContent="保存データを詳しく検査中 "+progress.index+"/"+progress.total+"件 · "+progress.name;
        }
      });
      if(result.status==="complete"){
        progressNode.textContent="詳細検査完了 · "+result.verifiedCount+"/"+result.checkedCount+"件のサイズが一致しました";
      }else if(result.status==="mismatch"){
        const details=result.mismatches.slice(0,3).map(item=>
          item.name+"（期待 "+(item.expectedBytes===null?"不明":item.expectedBytes)+" B／実際 "+(item.actualBytes===null?"不明":item.actualBytes)+" B）"
        ).join("、");
        progressNode.textContent="サイズ不一致 "+result.mismatchCount+"件"+(details?" · "+details:"");
      }else if(result.status==="unverifiable"){
        progressNode.textContent="詳細検査 "+result.checkedCount+"件中、"+result.unverifiableCount+"件は比較元サイズを確認できませんでした";
      }else{
        progressNode.textContent="保存データが見つからないか、一部欠損しています";
      }
    }catch(error){
      progressNode.textContent=error&&error.name==="AbortError"
        ?"詳しい検査を中止しました"
        :"詳しい検査に失敗しました（保存状態を確認できません）";
    }finally{
      storedDataInspectController=null;
      inspectButton.disabled=false;
      cancelButton.disabled=true;
      cancelButton.hidden=true;
      downloadButton.disabled=false;
      deleteButton.disabled=false;
      regionInputs.forEach(input=>input.disabled=false);
      refreshStorage();
      refreshInstalledStatus();
    }
  });
  $("cancelStoredDataInspect").addEventListener("click",()=>{
    if(storedDataInspectController)storedDataInspectController.abort();
  });
'''

OLD_RETRY_APP = """      const saved = await NaviDataManager.installed("chiba");
      if (!saved) {
        throw new Error("千葉県のオフラインデータが見つかりません。先に地域データをダウンロードしてください");
      }"""

NEW_RETRY_APP = """      const inspection = await NaviDataManager.inspectInstalled("chiba");
      if (inspection.status === "partial") {
        showGraphBootSafeMode("千葉県の保存データが一部欠損しています。設定から不足データを確認してください", { partialStorage: true });
        await loadOfflineMapOnly("chiba");
        $("turnInstruction").textContent = "道路データ Safe Mode";
        status("道路データが一部欠損しています。地図のみ表示中です。設定から不足データを確認してください");
        return;
      }
      if (inspection.status !== "complete") {
        throw new Error("千葉県のオフラインデータが見つかりません。先に地域データをダウンロードしてください");
      }"""

OLD_STARTUP_APP = """        const saved=await NaviDataManager.installed("chiba");
        if(saved){
          status("保存済みの千葉県データを読み込み中…");
          await loadOfflineRegion("chiba");
          $("turnInstruction").textContent="目的地を入力してください";
          status("千葉県の保存済みオフラインデータを読み込みました。GPS測位後に目的地を検索できます");
        }else{
          routeTo("千葉駅");
        }"""

NEW_STARTUP_APP = """        const inspection=await NaviDataManager.inspectInstalled("chiba");
        if(inspection.status==="complete"){
          status("保存済みの千葉県データを読み込み中…");
          await loadOfflineRegion("chiba");
          $("turnInstruction").textContent="目的地を入力してください";
          status("千葉県の保存済みオフラインデータを読み込みました。GPS測位後に目的地を検索できます");
        }else if(inspection.status==="partial"){
          showGraphBootSafeMode("千葉県の保存データが一部欠損しています。設定から不足データを確認してください", { partialStorage: true });
          try{
            await loadOfflineMapOnly("chiba");
          }catch(tileError){
            status("道路データ Safe Mode · オフライン地図も読み込めません: "+tileError.message);
          }
        }else{
          routeTo("千葉駅");
        }"""

OLD_RETRY_CATCH = """      console.warn("Manual offline region retry failed", error);
      showGraphBootSafeMode("道路データの再読み込みに失敗しました。Safe Modeを維持します: " + error.message);"""

NEW_RETRY_CATCH = """      console.warn("Manual offline region retry failed", error);
      showGraphBootSafeMode("道路データの再読み込みに失敗しました。Safe Modeを維持します: " + error.message);
      if(!NaviMapLibre.isReady())loadOfflineMapOnly("chiba").catch(tileError=>{
        status("道路データ Safe Mode · オフライン地図を表示できません: "+tileError.message);
      });"""

OLD_STARTUP_CATCH = """        console.warn("Offline region restore failed",error);
        showGraphBootSafeMode("保存データの読み込みに失敗しました。自動再試行を停止しました: " + error.message);"""

NEW_STARTUP_CATCH = """        console.warn("Offline region restore failed",error);
        showGraphBootSafeMode("保存データの読み込みに失敗しました。自動再試行を停止しました: " + error.message);
        if(!NaviMapLibre.isReady())loadOfflineMapOnly("chiba").catch(tileError=>{
          status("道路データ Safe Mode · オフライン地図を表示できません: "+tileError.message);
        });"""

def patch_app(source: str) -> str:
    selected_anchor = '''  const selectedRegion=()=>document.querySelector('input[name="region"]:checked')?.value||"chiba";'''
    if "async function refreshInstalledStatus()" in source:
        helper_start=source.index("  let installedStatusRevision=0;")
        helper_end=source.index("  async function refreshStorage()",helper_start)
        source=source[:helper_start]+APP_STATUS_HELPER+source[helper_end:]
    else:
        source=replace_once(source,selected_anchor,selected_anchor+"\n"+APP_STATUS_HELPER,
            "insert installed status and deep inspection controls")

    new_settings='$("settingsBtn").addEventListener("click",()=>{refreshInstalledStatus();$("settingsDialog").showModal()});'
    if new_settings not in source:
        source=replace_once(source,
            '$("settingsBtn").addEventListener("click",()=>$("settingsDialog").showModal());',
            new_settings,"refresh installed state when settings opens")

    old_radio_start = """  document.querySelectorAll('input[name="region"]').forEach(el=>el.addEventListener("change",async()=>{"""
    new_radio = """  document.querySelectorAll('input[name="region"]').forEach(el=>el.addEventListener("change",refreshInstalledStatus));"""
    if new_radio not in source:
        start_count=source.count(old_radio_start)
        if start_count!=1:raise ValueError("region status event: expected one start anchor")
        start=source.index(old_radio_start)
        end_marker="  }));"
        end=source.index(end_marker,start)
        source=source[:start]+new_radio+source[end+len(end_marker):]

    if 'refreshInstalledStatus()}' not in source:
        source=replace_once(source,
            '    }finally{btn.disabled=false;$("cancelDownload").disabled=true;refreshStorage()}',
            '    }finally{btn.disabled=false;$("cancelDownload").disabled=true;refreshStorage();refreshInstalledStatus()}',
            "refresh complete asset status after download")
    old_delete_anchor = "    refreshStorage();\n  });\n  document.querySelectorAll('input[name=\"region\"]')"
    new_delete_anchor = "    refreshStorage();refreshInstalledStatus();\n  });\n  document.querySelectorAll('input[name=\"region\"]')"
    if new_delete_anchor not in source:
        source=replace_once(source,old_delete_anchor,new_delete_anchor,
            "refresh complete asset status after delete")
    if '  refreshInstalledStatus();\n  $("closeSettings")' not in source:
        source=replace_once(source,
            '  refreshStorage();\n  $("closeSettings")',
            '  refreshStorage();\n  refreshInstalledStatus();\n  $("closeSettings")',
            "initial installed state check")

    source=replace_once(source,OLD_RETRY_APP,NEW_RETRY_APP,
        "partial region retry opens Settings instead of repeating the same check")
    source=replace_once(source,OLD_STARTUP_APP,NEW_STARTUP_APP,
        "partial region startup opens Settings instead of repeating the same check")
    source=replace_once(source,OLD_RETRY_CATCH,NEW_RETRY_CATCH,
        "retry failure preserves map-only fallback")
    source=replace_once(source,OLD_STARTUP_CATCH,NEW_STARTUP_CATCH,
        "startup failure preserves map-only fallback")

    source=replace_once(source,
        "function showGraphBootSafeMode(message) {",
        "function showGraphBootSafeMode(message, options = {}) {",
        "allow a repair-settings safe mode action")
    source=replace_once(source,
        '''    if (retry) retry.hidden = true;
    const notice = $("graphBootSafeNotice");''',
        '''    if (retry) retry.hidden = true;
    const settingsAction = $("openSettingsFromSafeMode");
    if (settingsAction) settingsAction.hidden = true;
    const notice = $("graphBootSafeNotice");''',
        "hide Safe Mode settings action when clearing Safe Mode")
    source=replace_once(source,
        '''    $("retryGraphBoot").hidden = false;
    $("turnInstruction").textContent = "道路データ Safe Mode";''',
        '''    const partialStorage = !!(options && options.partialStorage);
    $("retryGraphBoot").hidden = partialStorage;
    $("openSettingsFromSafeMode").hidden = !partialStorage;
    $("turnInstruction").textContent = "道路データ Safe Mode";''',
        "show Settings action for partial installed data")

    required=[
        '件の保存記録を確認','保存状態を確認できません（内部エラー）',
        '$("inspectStoredData").addEventListener',
        '$("cancelStoredDataInspect").addEventListener',
        'partialStorage: true','$("openSettingsFromSafeMode").hidden = !partialStorage',
        'NaviDataManager.verifyStoredAssetSizes(region'
    ]
    missing=[token for token in required if token not in source]
    if missing:raise ValueError("App detailed integrity UI patch incomplete: "+", ".join(missing))
    return source


def patch_index(source: str) -> str:
    source=replace_once(source,
        'id="downloadStatus" class="download-status" role="status">地域データはまだ保存されていません。</div>',
        'id="downloadStatus" class="download-status" role="status">地域データの保存状態を確認中…</div>',
        "replace fixed false download status")
    source=replace_once(source,
        '<button id="retryGraphBoot" class="primary" type="button" hidden>道路データを再試行</button>',
        '<button id="retryGraphBoot" class="primary" type="button" hidden>道路データを再試行</button>\n        <button id="openSettingsFromSafeMode" class="primary" type="button" hidden>設定を開く</button>',
        "add Safe Mode settings action for partial storage")
    source=replace_once(source,
        '''      <div class="data-actions">
        <button id="downloadRegion" class="primary" type="button">選択地域をダウンロード</button>
        <button id="cancelDownload" type="button" disabled>中止</button>
        <button id="deleteRegion" type="button">保存データ削除</button>
      </div>''',
        '''      <div class="data-actions">
        <button id="downloadRegion" class="primary" type="button">選択地域をダウンロード</button>
        <button id="cancelDownload" type="button" disabled>中止</button>
        <button id="deleteRegion" type="button">保存データ削除</button>
      </div>
      <div class="stored-data-inspection">
        <button id="inspectStoredData" type="button">保存データを詳しく検査</button>
        <button id="cancelStoredDataInspect" type="button" disabled hidden>検査を中止</button>
      </div>
      <p id="storedDataInspectProgress" class="note" role="status" hidden>詳細検査はまだ実行されていません。</p>''',
        "add user-invoked detailed inspection controls")
    required=('id="openSettingsFromSafeMode"','id="inspectStoredData"',
        'id="cancelStoredDataInspect"','id="storedDataInspectProgress"')
    missing=[item for item in required if item not in source]
    if missing:raise ValueError("Index detailed inspection controls incomplete: "+", ".join(missing))
    return source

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
