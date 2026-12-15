from __future__ import annotations
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apply_pmtiles_streaming_patch import patch_app_dir


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: test_pmtiles_streaming_patch.py <app-dir>")
    app_dir = Path(sys.argv[1])
    assert patch_app_dir(app_dir) is False, "patcher must be idempotent after application"
    manager = (app_dir / "js/data-manager.js").read_text(encoding="utf-8")
    adapter = (app_dir / "js/maplibre-adapter.js").read_text(encoding="utf-8")
    app = (app_dir / "js/app.js").read_text(encoding="utf-8")
    assert "streamPMTilesResponse" in manager
    assert "createChunkedPMTilesSource" in manager
    assert "保存済みPMTilesチャンクのSHA-256検証に失敗" in manager
    assert "cleanupAbandonedPMTilesStages" in manager
    assert 'store.put(chunk,key+":chunk:"+index)' in manager
    assert 'const prefix=key+":chunk:";' in manager
    assert "store.delete(storedKey)" in manager
    assert "async function deleteKeys(keys,openDatabase=openDB)" in manager
    assert "cleanupAbandonedPMTilesStages(maxAgeMs=86400000,openDatabase=openDB,readManifest=installed,removeKeys=deleteKeys,readValue=getStoredValue)" in manager
    assert "await deleteKeys(manifest.files)" in manager, "region removal must also delete staged chunk entries"
    assert "const isPMTiles=file.name?.toLowerCase().endsWith(\".pmtiles\")===true;" in manager
    start = manager.index("if(isPMTiles){", manager.index("const isPMTiles=file.name"))
    end = manager.index("const blob=await readWithProgress", start)
    pmtiles_branch = manager[start:end]
    assert "response.blob()" not in pmtiles_branch
    assert "readWithProgress" not in pmtiles_branch
    assert "new Blob" not in pmtiles_branch
    assert "await streamPMTilesResponse" in pmtiles_branch
    assert 'url: "pmtiles://" + sourceKey' in adapter
    assert "new pmtiles.PMTiles(source)" in adapter
    assert "const file = isByteSource ? null : new File([blob]" in adapter
    assert "function createPMTilesSourceFromRecord(region,storageKey,record,readChunk=getStoredValue)" in manager
    assert "record instanceof Blob" in manager
    assert "new window.pmtiles.FileSource(new File([record]" in manager
    assert "async function putPMTilesChunk(key,index,chunk,file,storedBytes,openDatabase=openDB)" in manager
    assert app.count("NaviDataManager.getPMTilesSource(region") == 2
    assert "NaviMapLibre.init(region,tileSource)" in app
    assert "NaviMapLibre.init(region, tileSource)" in app

    safe_start = app.index("async function loadOfflineMapOnly(region)")
    safe_end = app.index("async function decodePackageJSON(blob)", safe_start)
    safe_mode_helper = app[safe_start:safe_end]
    assert "NaviDataManager.getPMTilesSource(region, region)" in safe_mode_helper
    assert "NaviMapLibre.init(region, tileSource)" in safe_mode_helper
    assert "NaviDataManager.getAsset(region, region)" not in safe_mode_helper
    print("PASS: PMTiles uses verified chunked IndexedDB staging and a custom range source; removal handles chunk cleanup")


if __name__ == "__main__":
    main()
