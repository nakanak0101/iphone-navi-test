#!/usr/bin/env python3
"""Verify graph metadata remains readable after the raw routing JSON is released."""
from __future__ import annotations
import shutil, subprocess, sys, tempfile
from pathlib import Path

patcher=Path(sys.argv[1]).resolve()
app_dir=Path(sys.argv[2]).resolve()
with tempfile.TemporaryDirectory(prefix="graph-metadata-release-") as temp:
    clone=Path(temp)/"app"
    shutil.copytree(app_dir,clone)
    target=clone/"js/app.js"
    before=target.read_text(encoding="utf-8")
    start=before.index("async function loadOfflineRegion(")
    end=before.index("async function loadOfflineMapOnly(",start)
    block=before[start:end]
    assert "raw=null;" in block
    assert "NaviOSMGraph.toGraph(raw,{consume:true})" in block
    subprocess.run([sys.executable,str(patcher),"--app-dir",str(clone)],check=True)
    once=target.read_text(encoding="utf-8")
    start=once.index("async function loadOfflineRegion(")
    end=once.index("async function loadOfflineMapOnly(",start)
    block=once[start:end]
    assert "raw=null;" in block
    assert "raw.metadata?" not in block
    assert "raw.turnRestrictions?" not in block
    for expected in (
        "graph.metadata?.restrictionRelationsFound",
        "graph.metadata?.turnRestrictionsCompiled||graph.turnRestrictions?.length",
        "graph.metadata?.turnRestrictionsUnsupported",
        "graph.metadata?.turnRestrictionsOutsideGraph",
    ):
        assert expected in block
    subprocess.run([sys.executable,str(patcher),"--app-dir",str(clone)],check=True)
    assert target.read_text(encoding="utf-8")==once,"patcher is not idempotent"
    subprocess.run(["node","--check",str(target)],check=True)
print("PASS: metadata is read from graph after consume conversion; patcher idempotent; app.js parses")
