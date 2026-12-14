#!/usr/bin/env python3
"""Wait for an active Service Worker before reporting offline readiness."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys


OLD = '''  if("serviceWorker" in navigator && location.protocol!=="file:"){
    navigator.serviceWorker.register("./sw.js").then(()=>$("systemStatus").textContent="オフラインキャッシュ対応")
      .catch(()=>$("systemStatus").textContent="キャッシュ登録失敗");
  } else $("systemStatus").textContent="HTTPS環境で利用してください";'''


def patch_app(source: str) -> str:
    marker = 'navigator.serviceWorker.register("./sw.js",{updateViaCache:"none"})'
    if marker in source:
        required = (
            "await navigator.serviceWorker.ready",
            "const active=registration.active||navigator.serviceWorker.controller",
            'textContent="オフラインキャッシュ有効"',
            'textContent="キャッシュ登録失敗"',
        )
        missing = [item for item in required if item not in source]
        if missing:
            raise ValueError("Service Worker readiness patch is incomplete: " + ", ".join(missing))
        return source

    if source.count(OLD) != 1:
        raise ValueError("Expected exactly one known Service Worker registration status block")

    new = '''  if("serviceWorker" in navigator && location.protocol!=="file:"){
    navigator.serviceWorker.register("./sw.js",{updateViaCache:"none"})
      .then(async registration=>{
        await navigator.serviceWorker.ready;
        const active=registration.active||navigator.serviceWorker.controller;
        if(!active)throw new Error("アクティブなService Workerがありません");
        $("systemStatus").textContent="オフラインキャッシュ有効";
      })
      .catch(error=>{
        console.warn("Service Worker registration/readiness failed",error);
        $("systemStatus").textContent="キャッシュ登録失敗";
      });
  } else $("systemStatus").textContent="HTTPS環境で利用してください";'''
    return source.replace(OLD, new, 1)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    app_dir = parser.parse_args().app_dir.resolve()
    app_path = app_dir / "js" / "app.js"
    if not app_path.is_file():
        raise FileNotFoundError(f"App entry point not found: {app_path}")
    original = app_path.read_text(encoding="utf-8")
    patched = patch_app(original)
    if patched != original:
        app_path.write_text(patched, encoding="utf-8", newline="\n")
        print("Service Worker readiness status patch applied")
    else:
        print("Service Worker readiness status patch already applied")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
