#!/usr/bin/env python3
"""Apply narrowly scoped Safe Mode map recovery and live-GPS renderer fixes.

This patcher is a candidate for the packaged app source. It intentionally does
not modify routing, graph formats, GPS filtering, or permission behavior.
"""
from __future__ import annotations

import argparse
from pathlib import Path

OLD_GPS = '''    }else NaviMap.setPosition(p);
    $("speed").textContent=p.speed==null?"--":Math.round(p.speed*3.6);'''
NEW_GPS = '''    } else if (NaviMapLibre.isReady()) {
      // Safe Mode can show the MapLibre basemap without loading the routing graph.
      // Send the live fix to the renderer that is actually visible.
      NaviMapLibre.setGps(p.lon, p.lat, p.heading, p.speed);
    } else {
      NaviMap.setPosition(p);
    }
    $("speed").textContent=p.speed==null?"--":Math.round(p.speed*3.6);'''
OLD_BUILDING = "NaviMapLibre.setBuildingsEnabled(building3d);"
NEW_BUILDING = "NaviMapLibre.setBuildingsEnabled(buildings3d);"


def patch_app(source: str) -> str:
    if NEW_GPS in source:
        if OLD_GPS in source:
            raise ValueError("GPS renderer patch is only partially applied")
    else:
        count = source.count(OLD_GPS)
        if count != 1:
            raise ValueError(f"Expected one Safe Mode GPS renderer branch, found {count}")
        source = source.replace(OLD_GPS, NEW_GPS, 1)

    if OLD_BUILDING in source:
        count = source.count(OLD_BUILDING)
        if count != 1:
            raise ValueError(f"Expected one misspelled Safe Mode building flag, found {count}")
        source = source.replace(OLD_BUILDING, NEW_BUILDING, 1)
    elif NEW_BUILDING not in source:
        raise ValueError("Expected Safe Mode building flag call was not found")

    required = (
        "function handleGpsPosition(raw)",
        "NaviMapLibre.setGps(p.lon, p.lat, p.heading, p.speed);",
        "NaviMap.setPosition(p);",
        "NaviMapLibre.setBuildingsEnabled(buildings3d);",
    )
    missing = [item for item in required if item not in source]
    if missing:
        raise ValueError("Safe Mode/GPS patch validation failed: " + ", ".join(missing))
    return source


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", required=True)
    args = parser.parse_args()
    app_dir = Path(args.app_dir)
    target = app_dir / "js" / "app.js"
    if not target.is_file():
        raise SystemExit(f"Missing application source: {target}")
    original = target.read_text(encoding="utf-8")
    patched = patch_app(original)
    if patched != original:
        target.write_text(patched, encoding="utf-8", newline="")
    print(f"Safe Mode GPS marker patch verified: {target}")


if __name__ == "__main__":
    main()
