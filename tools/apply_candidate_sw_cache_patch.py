#!/usr/bin/env python3
"""Bump the derived test package service-worker cache to avoid stale app.js reuse."""
from __future__ import annotations
import argparse
import os
import stat
import tempfile
from pathlib import Path

OLD = 'const CACHE = "iphone-navi-shell-v164-offline";'
NEW = 'const CACHE = "iphone-navi-shell-v165-offline";'

def patch_source(source: str) -> str:
    old_count = source.count(OLD)
    new_count = source.count(NEW)
    if old_count == 1 and new_count == 0:
        updated = source.replace(OLD, NEW, 1)
    elif old_count == 0 and new_count == 1:
        updated = source
    else:
        raise ValueError(f"Expected exactly one v164 cache key or one v165 cache key; found v164={old_count}, v165={new_count}")
    required = (
        'self.skipWaiting()',
        'self.clients.claim()',
        'key.startsWith("iphone-navi-shell-v16") && key !== CACHE',
    )
    missing = [item for item in required if item not in updated]
    if missing:
        raise ValueError("Service-worker activation contract missing: " + ", ".join(missing))
    return updated

def write_atomic(path: Path, content: str) -> None:
    mode = stat.S_IMODE(path.stat().st_mode)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(content)
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    except Exception:
        try: os.unlink(temporary)
        except OSError: pass
        raise

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", type=Path, required=True)
    args = parser.parse_args()
    target = args.app_dir / "sw.js"
    if not target.is_file():
        raise SystemExit(f"Missing service worker: {target}")
    original = target.read_text(encoding="utf-8")
    try:
        updated = patch_source(original)
    except ValueError as error:
        raise SystemExit(str(error)) from error
    if updated != original:
        write_atomic(target, updated)
        print("Bumped test-candidate service-worker cache v164 -> v165")
    else:
        print("Test-candidate service-worker cache v165 already present")

if __name__ == "__main__":
    main()
