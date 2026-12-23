#!/usr/bin/env python3
"""Regenerate build-info only after all runtime patches and BUILD_ID embedding."""
from __future__ import annotations
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import stat
import tempfile
from pathlib import Path

def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def runtime_paths(root: Path) -> list[str]:
    paths = {p.relative_to(root).as_posix() for p in root.rglob("*.js") if p.is_file()}
    paths.update({"sw.js", "index.html", "css/navi.css", "manifest.webmanifest"})
    return sorted(paths)

def build_identity(root: Path) -> str:
    sw = (root / "sw.js").read_text(encoding="utf-8")
    app_module = (root / "js/build-id.js").read_text(encoding="utf-8")
    sw_match = re.search(r'const BUILD_ID = "([0-9a-f]{12})";', sw)
    js_match = re.search(r'window\.NAVI_BUILD_ID\s*=\s*"([0-9a-f]{12})"', app_module)
    if not sw_match or not js_match or sw_match.group(1) != js_match.group(1):
        raise ValueError("BUILD_ID mismatch between sw.js and js/build-id.js")
    cache_match = re.search(r'const CACHE = "iphone-navi-shell-" \+ \(BUILD_ID', sw)
    if not cache_match:
        raise ValueError("Service Worker cache is not derived from BUILD_ID")
    return sw_match.group(1)

def write_atomic(path: Path, content: str) -> None:
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    fd, temp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(content)
        os.chmod(temp, mode)
        os.replace(temp, path)
    except Exception:
        try: os.unlink(temp)
        except OSError: pass
        raise

def regenerate(root: Path, github_sha: str, pr_head_sha: str, base_sha: str,
               event: str, run_id: str, run_attempt: str) -> dict:
    path = root / "data/build-info.json"
    info = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"schemaVersion": 1}
    if not isinstance(info, dict):
        raise ValueError("build-info.json must contain an object")

    build_id = build_identity(root)
    runtime = {}
    for rel in runtime_paths(root):
        file_path = root / rel
        if not file_path.is_file():
            raise FileNotFoundError("runtime asset missing: " + rel)
        payload = file_path.read_bytes()
        runtime[rel] = {"bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest()}

    catalog_path = root / "data/catalog.json"
    catalog_bytes = catalog_path.read_bytes()
    info.update({
        "schemaVersion": int(info.get("schemaVersion", 1)),
        "createdAtUtc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "buildId": build_id,
        "githubSha": github_sha,
        "prHeadSha": pr_head_sha,
        "baseSha": base_sha,
        "event": event,
        "runId": str(run_id),
        "runAttempt": str(run_attempt),
        "runtimeJs": runtime,
        "catalog": {
            "path": "data/catalog.json",
            "bytes": len(catalog_bytes),
            "sha256": hashlib.sha256(catalog_bytes).hexdigest()
        }
    })
    write_atomic(path, json.dumps(info, ensure_ascii=False, indent=2) + "\n")
    return info

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", required=True, type=Path)
    parser.add_argument("--github-sha", required=True)
    parser.add_argument("--pr-head-sha", required=True)
    parser.add_argument("--base-sha", required=True)
    parser.add_argument("--event", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--run-attempt", required=True)
    args = parser.parse_args()
    result = regenerate(args.app_dir, args.github_sha, args.pr_head_sha,
                        args.base_sha, args.event, args.run_id, args.run_attempt)
    print(json.dumps({"buildId": result["buildId"], "runtimeFiles": len(result["runtimeJs"]),
                      "catalogSha256": result["catalog"]["sha256"]}, ensure_ascii=False))

if __name__ == "__main__":
    main()
