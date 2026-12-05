#!/usr/bin/env python3
"""Patch clean source twice and run Japanese address search regressions."""
import hashlib, shutil, subprocess, sys, tempfile
from pathlib import Path
patcher=Path(sys.argv[1]).resolve(); app=Path(sys.argv[2]).resolve()
with tempfile.TemporaryDirectory(prefix="search-patch-") as d:
    clone=Path(d)/"app"; shutil.copytree(app,clone)
    files=[clone/"js/osm-graph.js",clone/"sw.js"]
    run=lambda: subprocess.run([sys.executable,str(patcher),"--app-dir",str(clone)],check=True)
    run(); one=[hashlib.sha256(p.read_bytes()).hexdigest() for p in files]
    run(); two=[hashlib.sha256(p.read_bytes()).hexdigest() for p in files]
    assert one==two,"search patch is not idempotent"
    subprocess.run(["node",str(Path(__file__).with_name("address-search-regression.test.js"))],cwd=clone,check=True)
print("PASS: search patch applies and re-applies idempotently")
