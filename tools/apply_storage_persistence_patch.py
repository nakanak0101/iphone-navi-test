#!/usr/bin/env python3
"""Expose browser storage persistence state and report it in the offline UI."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys


def patch_storage(source: str) -> str:
    marker = "async function requestPersistence()"
    if marker in source:
        required = (
            "async function persisted()",
            "if(navigator.storage?.persisted) return navigator.storage.persisted();",
            "if(!storage?.persist)",
            "requestPersistence",
            "persisted",
        )
        missing = [item for item in required if item not in source]
        if missing:
            raise ValueError("Storage persistence API patch is incomplete: " + ", ".join(missing))
        return source

    old = (
        "  async function persist(){\n"
        "    if(navigator.storage?.persist) return navigator.storage.persist();\n"
        "    return false;\n"
        "  }\n"
        "  return {put,get,estimate,persist};"
    )
    new = (
        "  async function persisted(){\n"
        "    if(navigator.storage?.persisted) return navigator.storage.persisted();\n"
        "    return null;\n"
        "  }\n"
        "  async function requestPersistence(){\n"
        "    const storage=navigator.storage;\n"
        "    if(!storage?.persist){\n"
        "      let current=null;try{current=await persisted()}catch(_){}\n"
        "      return {supported:false,persisted:current};\n"
        "    }\n"
        "    let granted=false;\n"
        "    try{granted=await storage.persist()}catch(_){}\n"
        "    let current=null;try{current=await persisted()}catch(_){}\n"
        "    return {supported:true,granted:!!granted,persisted:current===true||granted===true};\n"
        "  }\n"
        "  async function persist(){\n"
        "    const result=await requestPersistence();\n"
        "    return result.persisted===true;\n"
        "  }\n"
        "  return {put,get,estimate,persist,persisted,requestPersistence};"
    )
    if source.count(old) != 1:
        raise ValueError("Expected exactly one known storage.js persist/export block")
    return source.replace(old, new, 1)


def patch_app(source: str) -> str:
    marker = "const persistence=await NaviStorage.requestPersistence();"
    if marker in source:
        required = (
            'typeof NaviStorage.persisted==="function"?await NaviStorage.persisted().catch(()=>null):null',
            "永続化済み",
            "永続化未確認",
            "NaviStorage.requestPersistence()",
        )
        missing = [item for item in required if item not in source]
        if 'NaviStorage.persist().then(v=>{if(v)status("ローカル保存領域の永続化を要求済み")}).catch(()=>{});' in source:
            missing.append("remove fire-and-forget startup persistence request")
        if missing:
            raise ValueError("App persistence UI patch is incomplete: " + ", ".join(missing))
        return source

    refresh_start = "  async function refreshStorage(){"
    refresh_end = '\n  }\n  $("refreshStorage").addEventListener("click",refreshStorage);'
    if source.count(refresh_start) != 1 or source.count(refresh_end) != 1:
        raise ValueError("Expected exactly one known refreshStorage function")
    start = source.index(refresh_start)
    end = source.index(refresh_end, start)
    new_refresh = (
        "  async function refreshStorage(){\n"
        "    const estimate=await NaviDataManager.storageEstimate().catch(()=>null);\n"
        '    const persistent=typeof NaviStorage.persisted==="function"?await NaviStorage.persisted().catch(()=>null):null;\n'
        '    const persistenceLabel=persistent===true?"永続化済み":persistent===false?"永続化未確認（ホーム画面に追加すると許可される場合があります。保存データは消える可能性）":"永続化状態を取得できません";\n'
        '    if(!estimate){$("storageUsage").textContent="保存容量情報は取得できません · "+persistenceLabel;return}\n'
        '    $("storageUsage").textContent="使用 "+NaviDataManager.formatBytes(estimate.usage||0)+" / 使用可能目安 "+NaviDataManager.formatBytes(estimate.quota||0)+" · "+persistenceLabel;\n'
        "  }"
    )
    patched = source[:start] + new_refresh + source[end + len("\n  }"):]

    download_anchor = "      const result=await NaviDataManager.download(region,p=>{"
    if patched.count(download_anchor) != 1:
        raise ValueError("Expected exactly one known regional download invocation")

    startup_line = '  NaviStorage.persist().then(v=>{if(v)status("ローカル保存領域の永続化を要求済み")}).catch(()=>{});'
    if patched.count(startup_line) != 1:
        raise ValueError("Expected exactly one startup persistence request")

    preamble = (
        "      const persistence=await NaviStorage.requestPersistence();\n"
        '      if(persistence.persisted===true){$("downloadStatus").textContent="永続化モードを確認しました。ダウンロードを開始します…"}\n'
        '      else if(persistence.supported===false){$("downloadStatus").textContent="このブラウザーでは永続化要求に対応していません。保存データが消える可能性があります"}\n'
        '      else{$("downloadStatus").textContent="永続化は未確認です。ブラウザーの容量整理で保存データが消える可能性があります"}\n'
    )
    patched = patched.replace(download_anchor, preamble + download_anchor, 1)
    patched = patched.replace(startup_line, "", 1)
    return patched


def patch_app_dir(app_dir: Path) -> bool:
    storage_path = app_dir / "js" / "storage.js"
    app_path = app_dir / "js" / "app.js"
    if not storage_path.is_file() or not app_path.is_file():
        raise FileNotFoundError("Expected js/storage.js and js/app.js")
    storage_old = storage_path.read_text(encoding="utf-8")
    app_old = app_path.read_text(encoding="utf-8")
    storage_new = patch_storage(storage_old)
    app_new = patch_app(app_old)
    changed = storage_new != storage_old or app_new != app_old
    if storage_new != storage_old:
        storage_path.write_text(storage_new, encoding="utf-8", newline="\n")
    if app_new != app_old:
        app_path.write_text(app_new, encoding="utf-8", newline="\n")
    return changed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    args = parser.parse_args()
    changed = patch_app_dir(args.app_dir)
    print("Storage persistence status patch " + ("applied" if changed else "already applied"))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
