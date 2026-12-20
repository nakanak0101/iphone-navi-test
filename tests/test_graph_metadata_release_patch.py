#!/usr/bin/env python3
"""Verify app metadata reads remain valid after the raw JSON reference is released."""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

patcher = Path(sys.argv[1]).resolve()
app_dir = Path(sys.argv[2]).resolve()

with tempfile.TemporaryDirectory(prefix="graph-metadata-release-") as temp:
    clone = Path(temp) / "app"
    shutil.copytree(app_dir, clone)
    target = clone / "js/app.js"

    before = target.read_text(encoding="utf-8")
    assert "graph=NaviOSMGraph.toGraph(raw);\n    raw=null;" in before
    assert before.count("raw.metadata?") == 3
    assert before.count("raw.turnRestrictions?") == 1

    subprocess.run(
        [sys.executable, str(patcher), "--app-dir", str(clone)],
        check=True,
    )
    once = target.read_text(encoding="utf-8")
    assert "raw=null;" in once
    assert "raw.metadata?" not in once
    assert "raw.turnRestrictions?" not in once
    assert "graph.metadata?.restrictionRelationsFound" in once
    assert "graph.metadata?.turnRestrictionsCompiled||graph.turnRestrictions?.length" in once
    assert "graph.metadata?.turnRestrictionsUnsupported" in once
    assert "graph.metadata?.turnRestrictionsOutsideGraph" in once

    subprocess.run(
        [sys.executable, str(patcher), "--app-dir", str(clone)],
        check=True,
    )
    twice = target.read_text(encoding="utf-8")
    assert once == twice, "patcher is not idempotent"
    subprocess.run(["node", "--check", str(target)], check=True)

print("PASS: graph metadata survives raw payload release; patch is idempotent and app.js parses")
