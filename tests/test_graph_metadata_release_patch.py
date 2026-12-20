#!/usr/bin/env python3
"""Verify app metadata reads remain valid after the raw JSON reference is released."""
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
    assert "graph=NaviOSMGraph.toGraph(raw);\n    raw=null;" in before
    start=before.index("  async function loadOfflineRegion(")
    end=before.index("  async function loadOfflineMapOnly(",start)
    load_block=before[start:end]
    assert load_block.count("raw.metadata?")==4
    assert load_block.count("raw.turnRestrictions?")==1
    subprocess.run([sys.executable,str(patcher),"--app-dir",str(clone)],check=True)
    once=target.read_text(encoding="utf-8")
    start=once.index("  async function loadOfflineRegion(")
    end=once.index("  async function loadOfflineMapOnly(",start)
    load_block=once[start:end]
    assert "raw=null;" in load_block
    assert "raw.metadata?" not in load_block
    assert "raw.turnRestrictions?" not in load_block
    for expected in (
        "graph.metadata?.restrictionRelationsFound",
        "graph.metadata?.turnRestrictionsCompiled||graph.turnRestrictions?.length",
        "graph.metadata?.turnRestrictionsUnsupported",
        "graph.metadata?.turnRestrictionsOutsideGraph",
    ): assert expected in load_block
    subprocess.run([sys.executable,str(patcher),"--app-dir",str(clone)],check=True)
    assert target.read_text(encoding="utf-8")==once,"patcher is not idempotent"
    subprocess.run(["node","--check",str(target)],check=True)
print("PASS: graph metadata survives raw payload release; patch is idempotent and app.js parses")
