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

def normalize_pr_fields(event: str, pr_head_sha: str | None, base_sha: str | None) -> tuple[str | None, str | None]:
    if event == "push":
        return None, None
    if event == "pull_request":
        if not pr_head_sha or not base_sha:
            raise ValueError("pull_request event requires pr_head_sha and base_sha")
        return pr_head_sha, base_sha
    return pr_head_sha or None, base_sha or None


def regenerate(root: Path, github_sha: str, pr_head_sha: str | None, base_sha: str | None,
               event: str, run_id: str, run_attempt: str,
               integration_head: str | None = None,
               parent_artifact_run_id: str | None = None,
               source_commit: str | None = None) -> dict:
    info_path = root / "data/build-info.json"
    info = json.loads(info_path.read_text(encoding="utf-8")) if info_path.exists() else {"schemaVersion": 1}
    if not isinstance(info, dict):
        raise ValueError("build-info.json must contain an object")

    # A push is an integration/build event, not a pull request. Keep the
    # pull-request-only fields empty so they cannot be mistaken for ancestry.
    pr_head_sha, base_sha = normalize_pr_fields(event, pr_head_sha, base_sha)

    if not github_sha:
        raise ValueError("github_sha is required")
    if not integration_head:
        integration_head = github_sha
    if not parent_artifact_run_id:
        parent_artifact_run_id = str(run_id)
    if not source_commit:
        source_commit = github_sha

    build_id = build_identity(root)
    runtime = {}
    for rel in runtime_paths(root):
        path = root / rel
        if not path.is_file():
            raise FileNotFoundError("runtime asset missing: " + rel)
        data = path.read_bytes()
        runtime[rel] = {"bytes": len(data), "sha256": sha256(data)}

    catalog_data = (root / "data/catalog.json").read_bytes()
    catalog = json.loads(catalog_data.decode("utf-8"))
    extra_files = {}
    for relative in (
        "decompress-memory-lab.html",
        "decompress-memory-lab-meta.json",
        "prototypes/v3-stream-converter.js",
    ):
        candidate = root / relative
        if candidate.is_file():
            data = candidate.read_bytes()
            extra_files[relative] = {"bytes": len(data), "sha256": sha256(data)}

    routing_graph = None
    metadata_path = root / "decompress-memory-lab-meta.json"
    if metadata_path.is_file():
        routing_graph = json.loads(metadata_path.read_text(encoding="utf-8"))
        required = ("nodeCount", "edgeCount", "expandedBytes", "wayCount",
                    "compressedBytes", "compressedSha256", "sourcePath")
        if not isinstance(routing_graph, dict) or any(key not in routing_graph for key in required):
            raise ValueError("decompression lab routing metadata is incomplete")
        source = routing_graph["sourcePath"]
        if source != "data/regions/chiba/chiba-routing.json.gz":
            raise ValueError("decompression lab metadata source path mismatch")
        region = catalog.get("regions", {}).get("chiba", {})
        files = region.get("files", []) if isinstance(region, dict) else []
        entry = next((item for item in files if isinstance(item, dict) and item.get("name") == "chiba-routing.json.gz"), None)
        if not entry:
            raise ValueError("catalog is missing the Chiba routing gzip entry")
        if routing_graph["compressedBytes"] != entry.get("bytes") or routing_graph["compressedSha256"] != entry.get("sha256"):
            raise ValueError("decompression lab metadata does not match the catalog routing gzip")
        for key in ("nodeCount", "edgeCount", "expandedBytes", "wayCount"):
            if not isinstance(routing_graph[key], int) or routing_graph[key] <= 0:
                raise ValueError("invalid decompression lab metadata field: " + key)
        if "prototypes/v3-stream-converter.js" not in extra_files:
            raise ValueError("decompression converter prototype is missing from candidate")
    info.update({
        "schemaVersion": int(info.get("schemaVersion", 1)),
        "createdAtUtc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "buildId": build_id,
        "githubSha": github_sha,
        "prHeadSha": pr_head_sha,
        "baseSha": base_sha,
        "integrationHead": integration_head,
        "parentArtifactRunId": str(parent_artifact_run_id),
        "sourceCommit": source_commit,
        "event": event,
        "runId": str(run_id),
        "runAttempt": str(run_attempt),
        "runtimeJs": runtime,
        "extraFiles": extra_files,
        "routingGraph": routing_graph,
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
    parser.add_argument("--pr-head-sha", default="")
    parser.add_argument("--base-sha", default="")
    parser.add_argument("--integration-head", default="")
    parser.add_argument("--parent-artifact-run-id", default="")
    parser.add_argument("--source-commit", default="")
    parser.add_argument("--event", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--run-attempt", required=True)
    args = parser.parse_args()
    info = regenerate(args.app_dir, args.github_sha, args.pr_head_sha or None,
                      args.base_sha or None, args.event, args.run_id, args.run_attempt,
                      integration_head=args.integration_head or None,
                      parent_artifact_run_id=args.parent_artifact_run_id or None,
                      source_commit=args.source_commit or None)
    print(json.dumps({
        "buildId": info["buildId"],
        "runtimeFiles": len(info["runtimeJs"]),
        "catalogSha256": info["catalog"]["sha256"]
    }, ensure_ascii=False))

if __name__ == "__main__":
    main()
