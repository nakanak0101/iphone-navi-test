#!/usr/bin/env python3
"""Create a reproducible manifest after the runtime package mode-normalization step."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
from pathlib import Path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_manifest(app_dir: Path, source_commit: str, workflow_run_id: str) -> dict:
    if not app_dir.is_dir():
        raise FileNotFoundError(f"application directory not found: {app_dir}")
    required = ["index.html", "sw.js", "js/app.js", "js/osm-graph.js", "js/navigation.js", "js/data-manager.js"]
    missing = [name for name in required if not (app_dir / name).is_file()]
    if missing:
        raise FileNotFoundError("missing runtime source files: " + ", ".join(missing))

    entries = []
    unsafe_modes = []
    for path in sorted(p for p in app_dir.rglob("*") if p.is_file()):
        relative = path.relative_to(app_dir).as_posix()
        mode = stat.S_IMODE(path.stat().st_mode)
        if mode & 0o077 == 0:
            unsafe_modes.append({"path": relative, "mode": oct(mode)})
        entries.append({
            "path": relative,
            "bytes": path.stat().st_size,
            "mode": oct(mode),
            "sha256": sha256_file(path),
        })
    if unsafe_modes:
        raise PermissionError("files unreadable by group/other: " + json.dumps(unsafe_modes))

    return {
        "schemaVersion": 1,
        "sourceCommit": source_commit,
        "workflowRunId": workflow_run_id,
        "requiredFiles": required,
        "fileCount": len(entries),
        "files": entries,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--source-commit", default=os.environ.get("GITHUB_SHA", ""))
    parser.add_argument("--workflow-run-id", default=os.environ.get("GITHUB_RUN_ID", ""))
    args = parser.parse_args()
    manifest = build_manifest(args.app_dir, args.source_commit, args.workflow_run_id)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"PASS: audited {manifest['fileCount']} runtime files; source={args.source_commit}; run={args.workflow_run_id}")


if __name__ == "__main__":
    main()
