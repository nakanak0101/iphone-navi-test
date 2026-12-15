#!/usr/bin/env python3
"""Patch a clean app twice and run the Japanese address/POI regression test."""
import hashlib
import os
import stat
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

patcher = Path(sys.argv[1]).resolve()
app = Path(sys.argv[2]).resolve()
regression = Path(__file__).resolve().with_name("address-search-regression.test.js")

with tempfile.TemporaryDirectory(prefix="search-patch-") as temp_dir:
    clone = Path(temp_dir) / "app"
    shutil.copytree(app, clone)

    files = [clone / "js/osm-graph.js", clone / "sw.js"]
    # mkstemp-based writers must preserve ordinary web-readable file modes.
    for path in files:
        os.chmod(path, 0o644)
    run_patch = lambda: subprocess.run(
        [sys.executable, str(patcher), "--app-dir", str(clone)],
        check=True
    )

    run_patch()
    first_hashes = [hashlib.sha256(path.read_bytes()).hexdigest() for path in files]
    run_patch()
    second_hashes = [hashlib.sha256(path.read_bytes()).hexdigest() for path in files]

    assert first_hashes == second_hashes, "search patch is not idempotent"
    modes = [stat.S_IMODE(path.stat().st_mode) for path in files]
    assert modes == [0o644, 0o644], f"search patch changed permissions: {modes}"

    subprocess.run(
        ["node", str(regression)],
        cwd=clone,
        check=True
    )

print("PASS: search patch applies, is idempotent, and passes Japanese search regressions")
