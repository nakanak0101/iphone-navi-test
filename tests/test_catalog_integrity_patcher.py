#!/usr/bin/env python3
"""Test PMTiles SHA-256 patching, output behavior, and idempotence."""
from __future__ import annotations

import ast
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

SOURCE = '''from pathlib import Path
import hashlib

def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def build_entries(paths):
    files = []
    for p in paths:
        if p.exists():
            entry = {"name": p.name, "bytes": p.stat().st_size}
            if p.suffix!=".pmtiles":entry["sha256"]=sha256(p)
            files.append(entry)
    return files
'''


def run(patcher: Path, app: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(patcher), "--app-dir", str(app)],
        text=True, capture_output=True, check=False,
    )


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: test_catalog_integrity_patcher.py <patcher.py>")
    patcher = Path(sys.argv[1]).resolve()
    if not patcher.is_file():
        raise SystemExit(f"patcher not found: {patcher}")

    with tempfile.TemporaryDirectory(prefix="catalog-integrity-patch-") as tmp:
        app = Path(tmp)
        tools = app / "tools"
        tools.mkdir()
        builder = tools / "build_region.py"
        builder.write_text(SOURCE, encoding="utf-8")

        first = run(patcher, app)
        assert first.returncode == 0, first.stderr
        patched = builder.read_text(encoding="utf-8")
        ast.parse(patched, filename=str(builder))
        assert 'if p.suffix!=".pmtiles"' not in patched
        assert patched.count('entry["sha256"]=sha256(p)') == 1
        first_digest = hashlib.sha256(builder.read_bytes()).hexdigest()

        second = run(patcher, app)
        assert second.returncode == 0, second.stderr
        second_digest = hashlib.sha256(builder.read_bytes()).hexdigest()
        assert first_digest == second_digest, "Patch is not idempotent"

        namespace: dict[str, object] = {}
        exec(compile(patched, str(builder), "exec"), namespace)
        payload_dir = app / "data"
        payload_dir.mkdir()
        gzip_file = payload_dir / "routes.json.gz"
        pmtiles_file = payload_dir / "chiba.pmtiles"
        gzip_file.write_bytes(b"routing")
        pmtiles_file.write_bytes(b"pmtiles")
        entries = namespace["build_entries"]([gzip_file, pmtiles_file])
        by_name = {entry["name"]: entry for entry in entries}
        assert by_name["routes.json.gz"]["sha256"] == hashlib.sha256(b"routing").hexdigest()
        assert by_name["chiba.pmtiles"]["sha256"] == hashlib.sha256(b"pmtiles").hexdigest()
        assert by_name["chiba.pmtiles"]["bytes"] == len(b"pmtiles")

    with tempfile.TemporaryDirectory(prefix="catalog-integrity-anchor-") as tmp:
        app = Path(tmp)
        tools = app / "tools"
        tools.mkdir()
        (tools / "build_region.py").write_text("def unrelated(): pass\n", encoding="utf-8")
        failed = run(patcher, app)
        assert failed.returncode != 0, "Unknown source variant must fail closed"

    with tempfile.TemporaryDirectory(prefix="catalog-integrity-one-line-") as tmp:
        app = Path(tmp)
        tools = app / "tools"
        tools.mkdir()
        # Real extracted V1.6.1 builder uses a compact one-line loop form.
        real_shape = """from pathlib import Path
def build_region():
    files = []
    for p in paths:
        entry = {"name": p.name, "bytes": p.stat().st_size}
        if p.suffix!=".pmtiles":entry["sha256"]=sha256(p)
        files.append(entry)
    return files
"""
        builder = tools / "build_region.py"
        builder.write_text(real_shape, encoding="utf-8")
        first = run(patcher, app)
        assert first.returncode == 0, first.stderr
        after_first = builder.read_text(encoding="utf-8")
        second = run(patcher, app)
        assert second.returncode == 0, second.stderr
        assert builder.read_text(encoding="utf-8") == after_first, "Real source form must be idempotent"

    print("PASS: PMTiles and gzip SHA-256 generation, idempotence, syntax, and fail-closed anchor")


if __name__ == "__main__":
    main()
