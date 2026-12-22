#!/usr/bin/env python3
"""Regenerate runtime JS provenance after patching a derived test candidate package."""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def regenerate(package_dir: Path, source_run_id: str, patch_commit: str) -> dict:
    info_path = package_dir / "data" / "build-info.json"
    js_dir = package_dir / "js"
    if not info_path.is_file() or not js_dir.is_dir():
        raise ValueError("package must contain data/build-info.json and js/")
    info = json.loads(info_path.read_text(encoding="utf-8"))
    if info.get("schemaVersion") != 1 or not isinstance(info.get("runtimeJs"), dict):
        raise ValueError("unsupported build-info schema; refusing to rewrite")
    runtime = {}
    for path in sorted(js_dir.glob("*.js")):
        if path.is_symlink() or not path.is_file():
            raise ValueError("runtime JS entries must be regular files")
        runtime[path.name] = {"bytes": path.stat().st_size, "sha256": sha256(path)}
    if not runtime or "app.js" not in runtime:
        raise ValueError("no app.js found in runtime JS directory")
    old_runtime = info["runtimeJs"]
    info["runtimeJs"] = runtime
    info["createdAtUtc"] = datetime.now(timezone.utc).isoformat()
    info["derivedCandidate"] = {
        "sourceWorkflowRunId": str(source_run_id),
        "patchCommit": str(patch_commit),
        "note": "Test-only package overlay; sourceCommit remains the parent package source build."
    }
    info_path.write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    changed = {}
    for name, rec in runtime.items():
        old = old_runtime.get(name)
        if old != rec:
            changed[name] = {"before": old, "after": rec}
    return {"runtimeJsCount": len(runtime), "changed": changed, "createdAtUtc": info["createdAtUtc"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package-dir", type=Path, required=True)
    parser.add_argument("--source-run-id", required=True)
    parser.add_argument("--patch-commit", required=True)
    args = parser.parse_args()
    try:
        report = regenerate(args.package_dir, args.source_run_id, args.patch_commit)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        raise SystemExit(str(error)) from error
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
