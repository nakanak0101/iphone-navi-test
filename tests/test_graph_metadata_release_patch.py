#!/usr/bin/env python3
"""Verify graph metadata remains readable after the raw routing JSON is released."""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

patcher = Path(sys.argv[1]).resolve()
app_dir = Path(sys.argv[2]).resolve()

CONVERSION = "NaviOSMGraph.toGraph(raw,{consume:true})"
RELEASE = "raw=null;"
EXPECTED = (
    "const restrictions=Number(graph.metadata?.restrictionRelationsFound||0);",
    "const compiled=Number(graph.metadata?.turnRestrictionsCompiled||graph.turnRestrictions?.length||0);",
    "const unsupported=Number(graph.metadata?.turnRestrictionsUnsupported||0);",
    "const outside=Number(graph.metadata?.turnRestrictionsOutsideGraph||0);",
)
LEGACY = (
    "const restrictions=Number(raw.metadata?.restrictionRelationsFound||0);",
    "const compiled=Number(raw.metadata?.turnRestrictionsCompiled||raw.turnRestrictions?.length||0);",
    "const unsupported=Number(raw.metadata?.turnRestrictionsUnsupported||0);",
    "const outside=Number(raw.metadata?.turnRestrictionsOutsideGraph||0);",
)


def verify(source: str) -> None:
    assert source.count(CONVERSION) == 1, "expected one consuming graph conversion"
    assert source.count(RELEASE) == 1, "expected one raw JSON release"
    conversion_index = source.index(CONVERSION)
    release_index = source.index(RELEASE)
    assert conversion_index < release_index, "raw JSON released before graph conversion"
    suffix = source[release_index + len(RELEASE):]
    for old in LEGACY:
        assert old not in suffix, f"stale raw metadata read remains: {old}"
    for expected in EXPECTED:
        assert suffix.count(expected) == 1, f"missing or duplicate graph metadata read: {expected}"


with tempfile.TemporaryDirectory(prefix="graph-metadata-release-") as temp:
    root = Path(temp)

    # First prove the guard repairs the known legacy shape without relying on
    # application function names or formatting boundaries.
    fixture = root / "fixture"
    (fixture / "js").mkdir(parents=True)
    fixture_app = fixture / "js" / "app.js"
    fixture_app.write_text(
        "let raw=JSON.parse(payload);\n"
        "graph=NaviOSMGraph.toGraph(raw,{consume:true});\n"
        "raw=null;\n"
        + "\n".join(LEGACY) + "\n",
        encoding="utf-8",
    )
    subprocess.run([sys.executable, str(patcher), "--app-dir", str(fixture)], check=True)
    repaired = fixture_app.read_text(encoding="utf-8")
    verify(repaired)
    subprocess.run([sys.executable, str(patcher), "--app-dir", str(fixture)], check=True)
    assert fixture_app.read_text(encoding="utf-8") == repaired, "fixture patcher is not idempotent"

    # Then validate the actual V1.6.1 app tree after the graph-memory patch.
    clone = root / "app"
    shutil.copytree(app_dir, clone)
    target = clone / "js" / "app.js"
    subprocess.run([sys.executable, str(patcher), "--app-dir", str(clone)], check=True)
    once = target.read_text(encoding="utf-8")
    verify(once)
    subprocess.run([sys.executable, str(patcher), "--app-dir", str(clone)], check=True)
    assert target.read_text(encoding="utf-8") == once, "app patcher is not idempotent"

print("PASS: metadata reads use converted graph after raw release; fixture repair and app patch are idempotent")
