#!/usr/bin/env python3
"""Replace per-route full graph spreads with prototype-backed virtual overlays."""
from __future__ import annotations
import argparse
from pathlib import Path
import sys

OLD_NODES = "    const nodes = { ...graph.nodes }, adjacency = { ...graph.adjacency };"
NEW_NODES = (
    "    // Share the large regional graph; only virtual endpoints are own properties.\n"
    "    const nodes = Object.create(graph.nodes);\n"
    "    const adjacency = Object.create(graph.adjacency);"
)
OLD_OVERLAY = "    const overlay = { ...graph, nodes, adjacency };"
NEW_OVERLAY = (
    "    const overlay = Object.create(graph);\n"
    "    overlay.nodes = nodes;\n"
    "    overlay.adjacency = adjacency;"
)


def patch_navigation(source: str) -> str:
    if NEW_NODES in source and NEW_OVERLAY in source:
        return source
    if source.count(OLD_NODES) != 1 or source.count(OLD_OVERLAY) != 1:
        raise ValueError("Expected exactly one known routeFromSnaps full-copy overlay")
    patched = source.replace(OLD_NODES, NEW_NODES, 1)
    patched = patched.replace(OLD_OVERLAY, NEW_OVERLAY, 1)
    if "{ ...graph.nodes }" in patched or "{ ...graph.adjacency }" in patched:
        raise ValueError("Full graph copies remain in navigation.js")
    return patched


def apply(app_dir: Path) -> bool:
    path = app_dir / "js" / "navigation.js"
    if not path.is_file():
        raise FileNotFoundError(path)
    original = path.read_text(encoding="utf-8")
    updated = patch_navigation(original)
    if original == updated:
        return False
    path.write_text(updated, encoding="utf-8", newline="\n")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    args = parser.parse_args()
    print("Navigation graph overlay " + ("applied" if apply(args.app_dir) else "already applied"))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
