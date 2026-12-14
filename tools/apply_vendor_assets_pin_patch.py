#!/usr/bin/env python3
"""Pin the Protomaps glyph/sprite archive to an immutable upstream commit."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

COMMIT = "028c18f713baecad011301ff7a69acc39bcc2ae7"
OLD = 'fetch "https://github.com/protomaps/basemaps-assets/archive/refs/heads/main.zip" "$ZIP"'
NEW = (
    '# Pin upstream assets to a reviewed immutable commit; do not build from moving main.\n'
    f'BASEMAPS_ASSETS_COMMIT="{COMMIT}"\n'
    'fetch "https://github.com/protomaps/basemaps-assets/archive/${BASEMAPS_ASSETS_COMMIT}.zip" "$ZIP"'
)


def patch_text(source: str) -> str:
    if COMMIT in source and "BASEMAPS_ASSETS_COMMIT" in source:
        if OLD in source or f'archive/${{BASEMAPS_ASSETS_COMMIT}}.zip' not in source:
            raise ValueError("Protomaps asset pin patch is partial or inconsistent")
        return source
    if source.count(OLD) != 1:
        raise ValueError("Expected exactly one moving Protomaps basemaps-assets URL")
    return source.replace(OLD, NEW, 1)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    app = parser.parse_args().app_dir.resolve()
    target = app / "tools" / "vendor_assets.sh"
    if not target.is_file():
        raise FileNotFoundError(f"Vendor asset script not found: {target}")
    original = target.read_text(encoding="utf-8")
    patched = patch_text(original)
    if patched != original:
        target.write_text(patched, encoding="utf-8", newline="\n")
        print(f"Protomaps offline assets pinned to {COMMIT}")
    else:
        print(f"Protomaps offline assets already pinned to {COMMIT}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
