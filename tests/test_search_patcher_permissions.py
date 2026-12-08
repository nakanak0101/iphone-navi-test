#!/usr/bin/env python3
"""Verify atomic search-patch writes preserve existing permission bits."""
import importlib.util
import stat
import sys
import tempfile
from pathlib import Path

patcher_path = Path(sys.argv[1]).resolve()
spec = importlib.util.spec_from_file_location("search_patch", patcher_path)
if spec is None or spec.loader is None:
    raise RuntimeError("Could not load search patcher")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

with tempfile.TemporaryDirectory(prefix="atomic-permissions-") as folder:
    root = Path(folder)
    for mode in (0o600, 0o640, 0o644, 0o750):
        target = root / f"mode-{mode:o}.txt"
        target.write_text("before", encoding="utf-8")
        target.chmod(mode)
        module.write_atomic(target, "after")
        actual = stat.S_IMODE(target.stat().st_mode)
        assert actual == mode, f"mode changed: expected {mode:o}, got {actual:o}"
        assert target.read_text(encoding="utf-8") == "after"

    created = root / "new-file.txt"
    module.write_atomic(created, "new")
    assert stat.S_IMODE(created.stat().st_mode) == 0o644

print("PASS: atomic write preserves 0600/0640/0644/0750 and creates new files as 0644")
