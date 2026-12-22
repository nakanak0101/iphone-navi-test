#!/usr/bin/env python3
"""Safely preserve small routing metadata before releasing the large raw JSON graph."""
from __future__ import annotations

import argparse
import os
import stat
import tempfile
from pathlib import Path

ANCHOR = "    graph=NaviOSMGraph.toGraph(raw);\n    raw=null;\n"
REPLACEMENT = (
    "    graph=NaviOSMGraph.toGraph(raw);\n"
    "    // Preserve the small diagnostics values before releasing the large parsed routing payload.\n"
    "    const rawMeta=raw.metadata||{}, rawTurnCount=Array.isArray(raw.turnRestrictions)?raw.turnRestrictions.length:0;\n"
    "    raw=null;\n"
)
READS = (
    ("raw.metadata?.restrictionRelationsFound", "rawMeta.restrictionRelationsFound"),
    ("raw.metadata?.turnRestrictionsCompiled||raw.turnRestrictions?.length", "rawMeta.turnRestrictionsCompiled||rawTurnCount"),
    ("raw.metadata?.turnRestrictionsUnsupported", "rawMeta.turnRestrictionsUnsupported"),
    ("raw.metadata?.turnRestrictionsOutsideGraph", "rawMeta.turnRestrictionsOutsideGraph"),
)


def patch_source(source: str) -> str:
    marker = "const rawMeta=raw.metadata||{}, rawTurnCount="
    if marker in source:
        for old, new in READS:
            if old in source or new not in source:
                raise ValueError("Partial or inconsistent raw metadata release patch")
        if source.count("raw=null;") < 1:
            raise ValueError("raw metadata marker exists without raw reference release")
        return source

    if source.count(ANCHOR) != 1:
        raise ValueError("Expected exactly one known graph-conversion/raw-release block; aborting")
    updated = source.replace(ANCHOR, REPLACEMENT, 1)
    for old, new in READS:
        if updated.count(old) != 1:
            raise ValueError(f"Expected exactly one later metadata read {old!r}; aborting")
        updated = updated.replace(old, new, 1)

    raw_release = updated.index("    raw=null;")
    for old, new in READS:
        if updated.find(old, raw_release) >= 0:
            raise ValueError(f"Unexpected raw metadata reference remains after release: {old}")
        if updated.find(new, raw_release) < 0:
            raise ValueError(f"Preserved metadata replacement missing after release: {new}")
    if updated.count(marker) != 1:
        raise ValueError("Patch marker count is not exactly one")
    return updated


def write_atomic(path: Path, content: str) -> None:
    mode = stat.S_IMODE(path.stat().st_mode)
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(content)
        os.chmod(temp_name, mode)
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", type=Path, required=True)
    args = parser.parse_args()
    target = args.app_dir / "js" / "app.js"
    if not target.is_file():
        raise SystemExit(f"Missing application source: {target}")
    original = target.read_text(encoding="utf-8")
    try:
        patched = patch_source(original)
    except ValueError as error:
        raise SystemExit(str(error)) from error
    if patched != original:
        write_atomic(target, patched)
        print("Patched raw metadata reads before raw graph release")
    else:
        print("Raw metadata release fix already present")


if __name__ == "__main__":
    main()
