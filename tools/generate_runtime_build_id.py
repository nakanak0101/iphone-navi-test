#!/usr/bin/env python3
"""Generate deterministic runtime BUILD_ID from shell/runtime/offline-asset bytes."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import re
import stat
import tempfile
from pathlib import Path

ARRAY_RE = {
    "SHELL": re.compile(r"const\s+SHELL\s*=\s*\[(.*?)\];", re.S),
    "REQUIRED_RUNTIME": re.compile(r"const\s+REQUIRED_RUNTIME\s*=\s*\[(.*?)\];", re.S),
}
STRING_RE = re.compile(r'"([^"]+)"')
EXCLUDED = {"sw.js", "js/build-id.js"}

def worker_array(source: str, name: str) -> list[str]:
    match = ARRAY_RE[name].search(source)
    if not match:
        raise ValueError(f"Could not find {name} in sw.js")
    return [item.replace("\\", "/") for item in STRING_RE.findall(match.group(1))]

def normalized(root: Path, raw: str) -> tuple[str, Path]:
    rel = raw.removeprefix("./").replace("\\", "/")
    if rel in ("", "."):
        return "", root
    path = (root / rel).resolve()
    if path != root and root not in path.parents:
        raise ValueError("asset path escapes package: " + raw)
    if not path.is_file():
        raise FileNotFoundError(f"BUILD_ID input missing: {rel}")
    return rel, path

def build_id(root: Path) -> str:
    source = (root / "sw.js").read_text(encoding="utf-8")
    inputs = set(worker_array(source, "SHELL") + worker_array(source, "REQUIRED_RUNTIME"))
    manifest_rel = "assets/protomaps/offline-assets.json"
    manifest_path = root / manifest_rel
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, list) or not manifest:
        raise ValueError("offline-assets.json must be a non-empty array")
    inputs.add(manifest_rel)
    for item in manifest:
        if not isinstance(item, str):
            raise ValueError("offline asset entries must be strings")
        inputs.add(item)

    digest = hashlib.sha256()
    for raw in sorted(inputs):
        rel, path = normalized(root, raw)
        if not rel or rel in EXCLUDED:
            continue
        digest.update(rel.encode("utf-8") + b"\0")
        file_hash = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                file_hash.update(chunk)
        digest.update(file_hash.digest() + b"\n")
    return digest.hexdigest()[:12]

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

def generate(root: Path) -> str:
    value = build_id(root)
    sw_path = root / "sw.js"
    source = sw_path.read_text(encoding="utf-8")
    pattern = r'const BUILD_ID = "[^"]+";'
    updated, count = re.subn(pattern, f'const BUILD_ID = "{value}";', source, count=1)
    if count != 1:
        raise ValueError("Expected exactly one BUILD_ID declaration in sw.js")
    write_atomic(sw_path, updated)
    write_atomic(root / "js/build-id.js", f'window.NAVI_BUILD_ID = "{value}";\n')
    return value

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", type=Path, required=True)
    args = parser.parse_args()
    print(generate(args.app_dir))

if __name__ == "__main__":
    main()
