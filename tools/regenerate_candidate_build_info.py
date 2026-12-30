#!/usr/bin/env python3
"""Regenerate build-info after all runtime patches and BUILD_ID embedding."""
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

ROOT_RUNTIME = {"sw.js", "index.html", "css/navi.css", "manifest.webmanifest"}
ARRAY_RE = {
    "SHELL": re.compile(r"const\s+SHELL\s*=\s*\[(.*?)\];", re.S),
    "REQUIRED_RUNTIME": re.compile(r"const\s+REQUIRED_RUNTIME\s*=\s*\[(.*?)\];", re.S),
}
STRING_RE = re.compile(r'"([^"]+)"')

def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def precache_runtime_paths(root: Path) -> set[str]:
    sw = (root / "sw.js").read_text(encoding="utf-8")
    paths = set()
    for name, pattern in ARRAY_RE.items():
        match = pattern.search(sw)
        if not match:
            raise ValueError("Could not find " + name + " in sw.js")
        for raw in STRING_RE.findall(match.group(1)):
            rel = raw.removeprefix("./").replace("\\", "/")
            if rel in ("", ".") or rel.startswith(("data/", "assets/")):
                continue
            candidate = (root / rel).resolve()
            if candidate != root.resolve() and root.resolve() not in candidate.parents:
                raise ValueError("precache path escapes package: " + raw)
            if not candidate.is_file():
                raise FileNotFoundError("precache runtime asset missing: " + rel)
            paths.add(rel)
    return paths

def runtime_paths(root: Path) -> list[str]:
    paths = {p.relative_to(root).as_posix() for p in root.rglob("*.js")
             if p.is_file() and not p.relative_to(root).as_posix().startswith(("data/", "assets/"))}
    paths.update(ROOT_RUNTIME)
    paths.update(precache_runtime_paths(root))
    return sorted(paths)

def build_identity(root: Path) -> str:
    sw = (root / "sw.js").read_text(encoding="utf-8")
    js = (root / "js/build-id.js").read_text(encoding="utf-8")
    sw_match = re.search(r'const BUILD_ID = "([0-9a-f]{12})";', sw)
    js_match = re.search(r'window\.NAVI_BUILD_ID\s*=\s*"([0-9a-f]{12})"', js)
    if not sw_match or not js_match or sw_match.group(1) != js_match.group(1):
        raise ValueError("BUILD_ID mismatch between sw.js and js/build-id.js")
    if 'const CACHE = "iphone-navi-shell-" + (BUILD_ID' not in sw:
        raise ValueError("SW cache name is not derived from BUILD_ID")
    return sw_match.group(1)

def write_atomic(path: Path, content: str) -> None:
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(content)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise

def regenerate(root: Path, github_sha: str, pr_head_sha: str, base_sha: str,
               event: str, run_id: str, run_attempt: str) -> dict:
    info_path = root / "data/build-info.json"
    info = json.loads(info_path.read_text(encoding="utf-8")) if info_path.exists() else {"schemaVersion": 1}
    if not isinstance(info, dict):
        raise ValueError("build-info.json must contain an object")

    build_id = build_identity(root)
    runtime = {}
    for rel in runtime_paths(root):
        path = root / rel
        if not path.is_file():
            raise FileNotFoundError("runtime asset missing: " + rel)
        data = path.read_bytes()
        runtime[rel] = {"bytes": len(data), "sha256": sha256(data)}

    catalog_data = (root / "data/catalog.json").read_bytes()
    extra_files = {}
    lab_path = root / "decompress-memory-lab.html"
    if lab_path.is_file():
        lab_data = lab_path.read_bytes()
        extra_files["decompress-memory-lab.html"] = {
            "bytes": len(lab_data),
            "sha256": sha256(lab_data)
        }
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
        "extraFiles": extra_files,
        "catalog": {
            "path": "data/catalog.json",
            "bytes": len(catalog_data),
            "sha256": sha256(catalog_data)
        }
    })
    write_atomic(info_path, json.dumps(info, ensure_ascii=False, indent=2) + "\n")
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
    info = regenerate(args.app_dir, args.github_sha, args.pr_head_sha,
                      args.base_sha, args.event, args.run_id, args.run_attempt)
    print(json.dumps({
        "buildId": info["buildId"],
        "runtimeFiles": len(info["runtimeJs"]),
        "catalogSha256": info["catalog"]["sha256"]
    }, ensure_ascii=False))

if __name__ == "__main__":
    main()
