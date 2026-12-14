#!/usr/bin/env python3
"""Apply the validated V1.6.2/V1.6.3 runtime patches in production order."""

from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys


PATCHERS = (
    "apply_search_patch.py",
    "apply_service_worker_cache_patch.py",
    "apply_graph_memory_patch.py",
    "apply_lazy_spatial_indexes_patch.py",
    "apply_lazy_spatial_indexes_patch.py",
    "apply_storage_preflight_patch.py",
    "apply_storage_persistence_patch.py",
    "apply_pwa_ready_status_patch.py",
    "apply_vendor_assets_pin_patch.py",
    "apply_osm_graph_compaction_patch.py",
    "apply_navigation_overlay_memory_patch.py",
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    app_dir = parser.parse_args().app_dir.resolve()
    if not (app_dir / "VERSION.txt").is_file():
        raise FileNotFoundError(f"Application source archive not found: {app_dir}")

    tool_dir = Path(__file__).resolve().parent
    for name in PATCHERS:
        patcher = tool_dir / name
        if not patcher.is_file():
            raise FileNotFoundError(f"Runtime patcher is missing: {patcher}")
        for pass_number in (1, 2):
            print(f"[{name}] idempotence pass {pass_number}/2", flush=True)
            subprocess.run(
                [sys.executable, str(patcher), "--app-dir", str(app_dir)],
                check=True,
            )
    print("All validated runtime patches are applied and idempotent.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
