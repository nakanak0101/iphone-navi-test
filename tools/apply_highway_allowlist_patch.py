#!/usr/bin/env python3
"""Apply the isolated passenger-car highway allow-list to a V1.6.1 source tree."""
from __future__ import annotations
import os, shutil, stat, sys, tempfile
from pathlib import Path

IMPORT_ANCHOR = "from __future__ import annotations\nimport re\n"
IMPORT_NEW = "from __future__ import annotations\nimport re\nfrom car_highway_rules import is_car_routable_highway\n"
COND_OLD = 'if not tags.get("highway") or tags.get("highway") in EXCLUDED or not access_allowed(tags):'
COND_NEW = "if not is_car_routable_highway(tags) or not access_allowed(tags):"


def patch_source(source: str) -> str:
    if "is_car_routable_highway(tags)" in source and COND_OLD not in source:
        return source
    if source.count(IMPORT_ANCHOR) != 1 or source.count(COND_OLD) != 1:
        raise ValueError("routing_rules.py: expected deny-list anchors not found exactly once")
    return source.replace(IMPORT_ANCHOR, IMPORT_NEW, 1).replace(COND_OLD, COND_NEW, 1)


def write_atomic(path: Path, content: str) -> None:
    mode = stat.S_IMODE(path.stat().st_mode)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(content)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except Exception:
        try: os.unlink(tmp)
        except OSError: pass
        raise


def patch_tree(app_dir: Path) -> list[str]:
    tools = app_dir / "tools"
    target = tools / "routing_rules.py"
    module_source = Path(__file__).with_name("car_highway_rules.py")
    if not target.is_file() or not module_source.is_file():
        raise ValueError("source tree must contain tools/routing_rules.py and the candidate car_highway_rules.py")
    original = target.read_text(encoding="utf-8")
    updated = patch_source(original)  # Fail before any write if anchors differ.
    destination = tools / "car_highway_rules.py"
    changed = []
    incoming = module_source.read_bytes()
    if not destination.exists() or destination.read_bytes() != incoming:
        destination.write_bytes(incoming)
        os.chmod(destination, 0o644)
        changed.append("tools/car_highway_rules.py")
    if updated != original:
        write_atomic(target, updated)
        changed.append("tools/routing_rules.py")
    return changed


def main(argv: list[str]) -> None:
    if len(argv) != 2:
        raise SystemExit("Usage: apply_highway_allowlist_patch.py <app_dir>")
    try:
        changed = patch_tree(Path(argv[1]).resolve())
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from error
    print("patched: " + ", ".join(changed) if changed else "already up to date")


if __name__ == "__main__":
    main(sys.argv)
