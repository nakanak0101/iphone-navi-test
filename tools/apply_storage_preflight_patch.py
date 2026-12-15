#!/usr/bin/env python3
"""Add a conservative storage-space preflight before regional downloads."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

MARKER = 'onProgress({phase:"preflight-unavailable",requiredBytes:total});'


def patch_data_manager(source: str) -> str:
    if MARKER in source:
        required = (
            'onProgress({phase:"preflight",requiredBytes:total,availableBytes:available,lowHeadroom:available<total*1.15});',
            'if(available<total)throw new Error("保存容量が不足しています。',
            'await storageEstimate()',
        )
        missing = [item for item in required if item not in source]
        if missing:
            raise ValueError("Data manager preflight patch is incomplete: " + ", ".join(missing))
        return source

    old = (
        '      const total=pkg.files.reduce((n,f)=>n+f.bytes,0);\n'
        '      if(!Number.isSafeInteger(total))throw new Error("配信パッケージの合計サイズが不正です");\n'
        '      let received=0;'
    )
    new = (
        '      const total=pkg.files.reduce((n,f)=>n+f.bytes,0);\n'
        '      if(!Number.isSafeInteger(total))throw new Error("配信パッケージの合計サイズが不正です");\n'
        '      let estimate=null;\n'
        '      try{estimate=await storageEstimate()}catch(_){}\n'
        '      if(estimate&&Number.isFinite(estimate.quota)&&Number.isFinite(estimate.usage)&&estimate.quota>0&&estimate.usage>=0){\n'
        '        const available=Math.max(0,estimate.quota-estimate.usage);\n'
        '        onProgress({phase:"preflight",requiredBytes:total,availableBytes:available,lowHeadroom:available<total*1.15});\n'
        '        if(available<total)throw new Error("保存容量が不足しています。必要 "+formatBytes(total)+"、空き容量の目安 "+formatBytes(available)+"。不要なデータを削除してから再試行してください");\n'
        '      }else{\n'
        '        onProgress({phase:"preflight-unavailable",requiredBytes:total});\n'
        '      }\n'
        '      let received=0;'
    )
    if source.count(old) != 1:
        raise ValueError("Expected exactly one known download size-calculation block")
    return source.replace(old, new, 1)


def patch_app(source: str) -> str:
    marker = 'if(p.phase==="preflight-unavailable")'
    if marker in source:
        required = (
            'p.phase==="preflight"',
            'NaviDataManager.formatBytes(p.requiredBytes)',
            'p.phase==="preflight-unavailable"',
        )
        missing = [item for item in required if item not in source]
        if missing:
            raise ValueError("App storage preflight UI patch is incomplete: " + ", ".join(missing))
        return source

    old = (
        '      const result=await NaviDataManager.download(region,p=>{\n'
        '        bar.style.width=p.percent+"%";\n'
        '        $("downloadStatus").textContent=`${p.file} を保存中 · ${Math.round(p.percent)}%`;\n'
        '      });'
    )
    new = (
        '      const result=await NaviDataManager.download(region,p=>{\n'
        '        if(p.phase==="preflight"){\n'
        '          bar.style.width="0%";\n'
        '          $("downloadStatus").textContent=`容量確認 · 必要 ${NaviDataManager.formatBytes(p.requiredBytes)} / 空き目安 ${NaviDataManager.formatBytes(p.availableBytes)}${p.lowHeadroom?" · 余裕が少なめ":""}`;\n'
        '          return;\n'
        '        }\n'
        '        if(p.phase==="preflight-unavailable"){\n'
        '          $("downloadStatus").textContent="空き容量の推定を取得できません。容量不足になる場合があります";\n'
        '          return;\n'
        '        }\n'
        '        bar.style.width=p.percent+"%";\n'
        '        $("downloadStatus").textContent=`${p.file} を保存中 · ${Math.round(p.percent)}%`;\n'
        '      });'
    )
    if source.count(old) != 1:
        raise ValueError("Expected exactly one known download progress UI block")
    return source.replace(old, new, 1)


def patch_app_dir(app_dir: Path) -> bool:
    manager_path = app_dir / "js" / "data-manager.js"
    app_path = app_dir / "js" / "app.js"
    if not manager_path.is_file() or not app_path.is_file():
        raise FileNotFoundError("Expected js/data-manager.js and js/app.js")
    manager_old = manager_path.read_text(encoding="utf-8")
    app_old = app_path.read_text(encoding="utf-8")
    manager_new = patch_data_manager(manager_old)
    app_new = patch_app(app_old)
    changed = manager_new != manager_old or app_new != app_old
    if manager_new != manager_old:
        manager_path.write_text(manager_new, encoding="utf-8", newline="\n")
    if app_new != app_old:
        app_path.write_text(app_new, encoding="utf-8", newline="\n")
    return changed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    args = parser.parse_args()
    changed = patch_app_dir(args.app_dir)
    print("Download storage preflight patch " + ("applied" if changed else "already applied"))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
