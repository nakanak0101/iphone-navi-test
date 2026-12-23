#!/usr/bin/env python3
"""Fix the Run #169 Safe Mode building flag typo without changing GPS dispatch."""
from __future__ import annotations
import argparse
from pathlib import Path

OLD = "NaviMapLibre.setBuildingsEnabled(building3d);"
NEW = "NaviMapLibre.setBuildingsEnabled(buildings3d);"

def patch_source(source: str) -> str:
    if source.count("async function loadOfflineMapOnly") != 1 or source.count("async function decodePackageJSON") != 1:
        raise ValueError("Expected exactly one loadOfflineMapOnly/decodePackageJSON boundary; refusing to write")
    start = source.find("async function loadOfflineMapOnly")
    end = source.find("async function decodePackageJSON", start)
    if start < 0 or end <= start:
        raise ValueError("Could not isolate loadOfflineMapOnly; refusing to write")
    safe_mode = source[start:end]
    old_count = safe_mode.count(OLD)
    new_count = safe_mode.count(NEW)
    if old_count == 1 and new_count == 0:
        fixed_function = safe_mode.replace(OLD, NEW, 1)
        updated = source[:start] + fixed_function + source[end:]
    elif old_count == 0 and new_count == 1:
        updated = source
    else:
        raise ValueError(
            "Expected exactly one known Safe Mode building flag call inside loadOfflineMapOnly; "
            f"found building3d={old_count}, buildings3d={new_count}"
        )
    updated_start = updated.find("async function loadOfflineMapOnly")
    updated_end = updated.find("async function decodePackageJSON", updated_start)
    safe_mode_after = updated[updated_start:updated_end]
    if safe_mode_after.count(NEW) != 1 or OLD in safe_mode_after:
        raise ValueError("Safe Mode building flag verification failed")
    return updated

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", type=Path, required=True)
    args = parser.parse_args()
    target = args.app_dir / "js" / "app.js"
    if not target.is_file():
        raise SystemExit(f"Missing application source: {target}")
    original = target.read_text(encoding="utf-8")
    try:
        updated = patch_source(original)
    except ValueError as error:
        raise SystemExit(str(error)) from error
    if updated != original:
        target.write_text(updated, encoding="utf-8", newline="")
        print("Fixed Safe Mode building flag typo: building3d -> buildings3d")
    else:
        print("Safe Mode building flag is already correct")

if __name__ == "__main__":
    main()
