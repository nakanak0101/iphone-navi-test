#!/usr/bin/env python3
from __future__ import annotations
import shutil, subprocess, sys, tempfile
from pathlib import Path
patcher=Path(sys.argv[1]).resolve();app_dir=Path(sys.argv[2]).resolve()
with tempfile.TemporaryDirectory(prefix="ios-gzip-message-") as temp:
    clone=Path(temp)/"app";shutil.copytree(app_dir,clone)
    target=clone/"js/app.js"
    before=target.read_text(encoding="utf-8")
    assert before.count('throw new Error("このSafariはgzip展開に対応していません")')==1
    subprocess.run([sys.executable,str(patcher),"--app-dir",str(clone)],check=True)
    once=target.read_text(encoding="utf-8")
    assert once.count("iOS 16.4以降のSafariが必要です")==1
    assert "DecompressionStream(\"gzip\")" in once
    subprocess.run([sys.executable,str(patcher),"--app-dir",str(clone)],check=True)
    assert target.read_text(encoding="utf-8")==once
    subprocess.run(["node","--check",str(target)],check=True)
print("PASS: iOS compatibility fallback message, idempotency and app.js syntax")
