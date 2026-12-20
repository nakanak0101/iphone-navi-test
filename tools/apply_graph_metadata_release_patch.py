#!/usr/bin/env python3
"""Keep post-conversion metadata reads on the graph after raw JSON is released."""
from __future__ import annotations

import argparse
import os
import stat
import tempfile
from pathlib import Path


REPLACEMENTS = (
    ("const restrictions=Number(raw.metadata?.restrictionRelationsFound||0);",
     "const restrictions=Number(graph.metadata?.restrictionRelationsFound||0);"),
    ("const compiled=Number(raw.metadata?.turnRestrictionsCompiled||raw.turnRestrictions?.length||0);",
     "const compiled=Number(graph.metadata?.turnRestrictionsCompiled||graph.turnRestrictions?.length||0);"),
    ("const unsupported=Number(raw.metadata?.turnRestrictionsUnsupported||0);",
     "const unsupported=Number(graph.metadata?.turnRestrictionsUnsupported||0);"),
    ("const outside=Number(raw.metadata?.turnRestrictionsOutsideGraph||0);",
     "const outside=Number(graph.metadata?.turnRestrictionsOutsideGraph||0);"),
)


def write_atomic(path: Path, content: str) -> None:
    mode = stat.S_IMODE(path.stat().st_mode)
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(content)
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def patch(app_dir: Path) -> None:
    target = app_dir / "js/app.js"
    source = target.read_text(encoding="utf-8")
    start = source.find("  async function loadOfflineRegion(")
    end = source.find("  async function loadOfflineMapOnly(", start + 1)
    if start < 0 or end < 0:
        raise SystemExit("Could not locate loadOfflineRegion block")

    block = source[start:end]
    updated = block
    changed = 0
    for old, new in REPLACEMENTS:
        old_count = updated.count(old)
        new_count = updated.count(new)
        if old_count == 1 and new_count == 0:
            updated = updated.replace(old, new, 1)
            changed += 1
        elif old_count == 0 and new_count == 1:
            continue
        else:
            raise SystemExit(
                "Unexpected loadOfflineRegion metadata shape: "
                + old.split("=", 1)[0]
                + f" (old={old_count}, new={new_count})"
            )

    if changed:
        write_atomic(target, source[:start] + updated + source[end:])
    print("Graph metadata reads use converted graph" if changed else "Graph metadata patch already applied")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", type=Path, required=True)
    patch(parser.parse_args().app_dir.resolve())
