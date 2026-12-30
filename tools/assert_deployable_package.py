#!/usr/bin/env python3
"""Reject test-only candidate files or provenance before a release is deployed."""
from __future__ import annotations
import argparse
import json
import zipfile
from pathlib import Path

MARKER = "TEST_CANDIDATE_NOT_RELEASE.txt"

def derived_candidate(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "derivedCandidate" and item is True:
                return True
            if derived_candidate(item):
                return True
    elif isinstance(value, list):
        return any(derived_candidate(item) for item in value)
    return False

def inspect_build_info(data: bytes, label: str) -> None:
    try:
        info = json.loads(data.decode("utf-8"))
    except Exception as error:
        raise ValueError(label + ": invalid build-info JSON") from error
    if derived_candidate(info):
        raise ValueError(label + ": derivedCandidate is true")

def verify_deployable(root: Path) -> dict:
    root = root.resolve()
    if not root.is_dir():
        raise ValueError("package root is not a directory")
    checked = 0
    for path in root.rglob("*"):
        if path.is_symlink():
            continue
        if path.is_file() and path.name == MARKER:
            raise ValueError(path.relative_to(root).as_posix() + ": test-candidate marker present")
        if path.is_file() and path.name == "build-info.json":
            inspect_build_info(path.read_bytes(), path.relative_to(root).as_posix())
            checked += 1
        if path.is_file() and path.suffix.lower() == ".zip":
            try:
                with zipfile.ZipFile(path) as archive:
                    names = set(archive.namelist())
                    if any(Path(name).name == MARKER for name in names):
                        raise ValueError(path.relative_to(root).as_posix() + ": archive contains test-candidate marker")
                    for name in names:
                        if Path(name).name == "build-info.json":
                            inspect_build_info(archive.read(name), path.relative_to(root).as_posix() + "!" + name)
                            checked += 1
            except zipfile.BadZipFile:
                raise ValueError(path.relative_to(root).as_posix() + ": invalid ZIP archive")
    return {"buildInfoFilesChecked": checked, "releaseCandidate": True}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package_dir", type=Path)
    args = parser.parse_args()
    try:
        result = verify_deployable(args.package_dir)
    except Exception as error:
        raise SystemExit("FAIL: " + str(error)) from error
    print("PASS: deployable candidate " + json.dumps(result, sort_keys=True))

if __name__ == "__main__":
    main()
