#!/usr/bin/env python3
"""Add stage-diagnostics.js to the offline shell and bump its cache namespace."""
from __future__ import annotations
import argparse
from pathlib import Path
import re
import sys

OLD_CACHE = 'const CACHE = "iphone-navi-shell-v163-offline";'
NEW_CACHE = 'const CACHE = "iphone-navi-shell-v164-offline";'
SCRIPT = '  "./js/stage-diagnostics.js",'
ANCHOR = 'const SHELL = ['


def patch_text(source: str) -> str:
    if NEW_CACHE in source and SCRIPT in source:
        shell = source.split("const SHELL = [", 1)[1].split("];", 1)[0]
        if SCRIPT not in shell:
            raise ValueError("stage-diagnostics.js exists outside the SHELL")
        return source
    if source.count(OLD_CACHE) != 1:
        raise ValueError("Expected exactly one v163 shell-cache namespace")
    if source.count(ANCHOR) != 1 or source.count("];") < 1:
        raise ValueError("Expected exactly one Service Worker SHELL array")
    shell = source.split("const SHELL = [", 1)[1].split("];", 1)[0]
    if '"./js/navigation.js"' not in shell:
        raise ValueError("Expected navigation.js in the Service Worker SHELL")
    if '"./js/app.js"' not in shell:
        raise ValueError("Expected app.js in the Service Worker SHELL")
    if SCRIPT.strip() in shell:
        raise ValueError("Unexpected partial stage-diagnostics SHELL entry")
    updated = source.replace(OLD_CACHE, NEW_CACHE, 1)
    updated = updated.replace(ANCHOR, ANCHOR + "\\n" + SCRIPT, 1)
    shell = updated.split("const SHELL = [", 1)[1].split("];", 1)[0]
    if SCRIPT not in shell:
        raise ValueError("Failed to add stage-diagnostics.js to SHELL")
    return updated


def apply(app_dir: Path) -> bool:
    path = app_dir / "sw.js"
    if not path.is_file():
        raise FileNotFoundError(path)
    before = path.read_text(encoding="utf-8")
    after = patch_text(before)
    if before == after:
        return False
    path.write_text(after, encoding="utf-8", newline="\n")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    args = parser.parse_args()
    print("Stage diagnostics precache " + ("applied" if apply(args.app_dir) else "already applied"))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
