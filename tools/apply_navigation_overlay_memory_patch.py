#!/usr/bin/env python3
"""Avoid cloning million-entry OSM node and adjacency dictionaries per route."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

OLD_NODES = "    const nodes = { ...graph.nodes }, adjacency = { ...graph.adjacency };"
NEW_NODES = """    // The regional graph can have millions of keys. Prototype overlays shadow only
    // virtual start/goal nodes and changed adjacency lists without cloning the base maps.
    const nodes = Object.create(graph.nodes);
    const adjacency = Object.create(graph.adjacency);"""
OLD_GRAPH = "    const overlay = { ...graph, nodes, adjacency };"
NEW_GRAPH = """    const overlay = Object.create(graph);
    overlay.nodes = nodes;
    overlay.adjacency = adjacency;"""


def patch_navigation(source: str) -> str:
    marker = "const nodes = Object.create(graph.nodes);"
    if marker in source:
        required = (
            "const adjacency = Object.create(graph.adjacency);",
            "const overlay = Object.create(graph);",
            "overlay.nodes = nodes;",
            "overlay.adjacency = adjacency;",
        )
        missing = [item for item in required if item not in source]
        if missing or OLD_NODES in source or OLD_GRAPH in source:
            raise ValueError("Navigation overlay patch is partial: " + ", ".join(missing))
        return source
    if source.count(OLD_NODES) != 1 or source.count(OLD_GRAPH) != 1:
        raise ValueError("Expected exactly one known route overlay clone block")
    return source.replace(OLD_NODES, NEW_NODES, 1).replace(OLD_GRAPH, NEW_GRAPH, 1)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    app = parser.parse_args().app_dir.resolve()
    target = app / "js" / "navigation.js"
    if not target.is_file():
        raise FileNotFoundError(f"Navigation module not found: {target}")
    original = target.read_text(encoding="utf-8")
    patched = patch_navigation(original)
    if patched != original:
        target.write_text(patched, encoding="utf-8", newline="\n")
        print("Million-entry route overlay copy removed")
    else:
        print("Prototype-based route overlay already applied")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
