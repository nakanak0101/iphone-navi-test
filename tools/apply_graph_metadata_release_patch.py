#!/usr/bin/env python3
"""Guard metadata reads after the raw routing payload has been released."""
from __future__ import annotations

import argparse
import os
import stat
import tempfile
from pathlib import Path

CONVERSION = "NaviOSMGraph.toGraph(raw,{consume:true})"
RELEASE = "raw=null;"

REPLACEMENTS = (
    (
        "const restrictions=Number(raw.metadata?.restrictionRelationsFound||0);",
        "const restrictions=Number(graph.metadata?.restrictionRelationsFound||0);",
    ),
    (
        "const compiled=Number(raw.metadata?.turnRestrictionsCompiled||raw.turnRestrictions?.length||0);",
        "const compiled=Number(graph.metadata?.turnRestrictionsCompiled||graph.turnRestrictions?.length||0);",
    ),
    (
        "const unsupported=Number(raw.metadata?.turnRestrictionsUnsupported||0);",
        "const unsupported=Number(graph.metadata?.turnRestrictionsUnsupported||0);",
    ),
    (
        "const outside=Number(raw.metadata?.turnRestrictionsOutsideGraph||0);",
        "const outside=Number(graph.metadata?.turnRestrictionsOutsideGraph||0);",
    ),
)


def write_atomic(path: Path, content: str) -> None:
    mode = stat.S_IMODE(path.stat().st_mode)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(content)
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def patch_source(source: str) -> str:
    if source.count(CONVERSION) != 1:
        raise SystemExit("Expected exactly one consuming graph-conversion call")
    if source.count(RELEASE) != 1:
        raise SystemExit("Expected exactly one raw routing JSON release")
    release_index = source.index(RELEASE)
    if source.index(CONVERSION) > release_index:
        raise SystemExit("Raw JSON is released before consuming graph conversion")

    prefix = source[: release_index + len(RELEASE)]
    suffix = source[release_index + len(RELEASE) :]
    updated = suffix
    for old, new in REPLACEMENTS:
        old_count = updated.count(old)
        new_count = updated.count(new)
        if old_count == 1 and new_count == 0:
            updated = updated.replace(old, new, 1)
        elif old_count == 0 and new_count == 1:
            continue
        else:
            raise SystemExit(
                f"Unexpected metadata reference shape after raw release "
                f"(old={old_count}, graph={new_count})"
            )

    for old, new in REPLACEMENTS:
        if old in updated or updated.count(new) != 1:
            raise SystemExit("Metadata reads are not exclusively sourced from the converted graph")
    return prefix + updated


def patch(app_dir: Path) -> None:
    target = app_dir / "js" / "app.js"
    source = target.read_text(encoding="utf-8")
    updated = patch_source(source)
    if updated != source:
        write_atomic(target, updated)
        print("Graph metadata reads repaired to use converted graph")
    else:
        print("Graph metadata reads already use converted graph")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", type=Path, required=True)
    patch(parser.parse_args().app_dir.resolve())
