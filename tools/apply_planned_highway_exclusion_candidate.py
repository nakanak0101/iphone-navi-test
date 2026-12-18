#!/usr/bin/env python3
"""Apply an isolated candidate exclusion for highway=planned.

This patcher is intentionally NOT wired into the Chiba build workflow. It is a
candidate experiment for review and route-quality comparison only.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys


EXPECTED = {
    "footway", "path", "cycleway", "bridleway", "steps",
    "pedestrian", "construction", "proposed",
}
PATTERN = re.compile(r"(?m)^EXCLUDED\s*=\s*(\{[^\n]*\})\s*$")


def patch_source(source: str) -> str:
    matches = list(PATTERN.finditer(source))
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one EXCLUDED set; found {len(matches)}")
    literal = matches[0].group(1)
    try:
        current = set(eval(literal, {"__builtins__": {}}, {}))
    except Exception as exc:
        raise ValueError("EXCLUDED set is not a safe literal") from exc
    if not EXPECTED.issubset(current):
        missing = sorted(EXPECTED - current)
        raise ValueError("EXCLUDED set differs from Run #158 baseline; missing " + ", ".join(missing))
    if "planned" in current:
        return source
    # Add only the verified missing class; preserve the existing source order.
    replacement = literal[:-1] + ', "planned"}'
    patched = source[:matches[0].start(1)] + replacement + source[matches[0].end(1):]
    if patched.count('EXCLUDED =') != 1 or '"planned"' not in patched:
        raise ValueError("planned exclusion patch did not produce the expected source")
    return patched


def patch_app_dir(app_dir: Path) -> bool:
    target = app_dir / "tools" / "routing_rules.py"
    if not target.is_file():
        raise FileNotFoundError(f"routing rules source not found: {target}")
    original = target.read_text(encoding="utf-8")
    patched = patch_source(original)
    if patched == original:
        return False
    target.write_text(patched, encoding="utf-8")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    args = parser.parse_args()
    changed = patch_app_dir(args.app_dir)
    print("planned highway exclusion candidate " + ("applied" if changed else "already present"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
