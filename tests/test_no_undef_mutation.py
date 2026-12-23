#!/usr/bin/env python3
"""Prove ESLint no-undef catches the historical building3d typo by mutation."""
from __future__ import annotations
import argparse
import subprocess
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--app-js", required=True, type=Path)
parser.add_argument("--eslint", required=True, type=Path)
parser.add_argument("--config", required=True, type=Path)
args = parser.parse_args()

source = args.app_js.read_text(encoding="utf-8")
start = source.find("async function loadOfflineMapOnly")
end = source.find("async function decodePackageJSON", start)
if start < 0 or end <= start:
    raise SystemExit("Could not isolate loadOfflineMapOnly; aborting mutation test")
function_source = source[start:end]
old = "NaviMapLibre.setBuildingsEnabled(buildings3d);"
new = "NaviMapLibre.setBuildingsEnabled(building3d);"
if function_source.count(old) != 1:
    raise SystemExit("Expected exactly one Safe Mode buildings3d call inside loadOfflineMapOnly; aborting mutation test")

mutated_function = function_source.replace(old, new, 1)
mutated = source[:start] + mutated_function + source[end:]
target = args.app_js.with_name("app-no-undef-mutation.js")
try:
    target.write_text(mutated, encoding="utf-8")
    result = subprocess.run(
        [str(args.eslint), "--config", str(args.config), str(target)],
        cwd=args.config.parent,
        text=True, capture_output=True, check=False,
    )
    output = result.stdout + result.stderr
    if result.returncode == 0:
        raise SystemExit("FAIL: ESLint accepted the intentionally undefined building3d identifier")
    if "building3d" not in output or "no-undef" not in output:
        raise SystemExit("FAIL: ESLint failed, but did not identify building3d/no-undef:\n" + output)
    print("PASS: ESLint no-undef rejects the historical building3d mutation")
finally:
    target.unlink(missing_ok=True)
