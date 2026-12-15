#!/usr/bin/env python3
"""Pin Protomaps glyph/sprite assets and verify the browser runtime bytes."""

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
RUNTIME_ANCHOR = 'fetch "https://unpkg.com/@protomaps/basemaps@5.7.2/dist/basemaps.js" "$VENDOR/basemaps.js"'
CHECK_MARKER = "# Verify the exact browser runtime bytes used by this offline release."
CHECKSUMS = {
    "vendor/maplibre-gl.js": "1525f971223d81f169f049f1ce50083e6f1643aa6b0ea0716653a550d2d57fc2",
    "vendor/maplibre-gl.css": "43c1d886b5fdf0aac4e7135bd6f84b823d9f48283a648012665f9be52c01389f",
    "vendor/pmtiles.js": "afc49d216fd24c0a3c0ff3cd2e0c62d6cdaf062854c3dced778dcab168824f79",
    "vendor/basemaps.js": "551864f01da1bfe3005e99987197f22f56d0c35f9a10fa1727a889e2434af16d",
}
CHECK_BLOCK = (
    CHECK_MARKER + "\n"
    "(\n"
    '  cd "$ROOT"\n'
    "  printf '%s\\n' \\\n"
    + "".join(f"    '{digest}  {path}' \\\n" for path, digest in CHECKSUMS.items()).rstrip("\n\\")
    + " | sha256sum --check --strict\n"
    ")"
)


def patch_text(source: str) -> str:
    updated = source
    if COMMIT in updated and "BASEMAPS_ASSETS_COMMIT" in updated:
        if OLD in updated or f'archive/${{BASEMAPS_ASSETS_COMMIT}}.zip' not in updated:
            raise ValueError("Protomaps asset pin patch is partial or inconsistent")
    else:
        if updated.count(OLD) != 1:
            raise ValueError("Expected exactly one moving Protomaps basemaps-assets URL")
        updated = updated.replace(OLD, NEW, 1)

    if CHECK_MARKER in updated:
        missing = [f"{digest}  {path}" for path, digest in CHECKSUMS.items() if f"{digest}  {path}" not in updated]
        if missing:
            raise ValueError("Browser runtime checksum block is partial: " + ", ".join(missing))
        return updated

    if updated.count(RUNTIME_ANCHOR) != 1:
        raise ValueError("Expected exactly one pinned Protomaps Basemaps browser-runtime fetch")
    return updated.replace(RUNTIME_ANCHOR, RUNTIME_ANCHOR + "\n" + CHECK_BLOCK, 1)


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
        print(f"Protomaps assets pinned to {COMMIT}; four browser runtime hashes enforced")
    else:
        print(f"Protomaps assets and browser runtime hashes already pinned")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
