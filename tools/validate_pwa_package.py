#!/usr/bin/env python3
"""Validate that a prepared iPhone NAVI PWA package is internally offline-complete."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def fail(message: str) -> None:
    raise SystemExit("PWA package validation failed: " + message)


def quoted_array(source: str, name: str) -> list[str]:
    match = re.search(rf"const {re.escape(name)} = \[(.*?)\];", source, re.S)
    if not match:
        fail(f"Service Worker {name} array is missing")
    return re.findall(r'"([^"]+)"', match.group(1))


def local_path(root: Path, value: str, label: str) -> Path:
    if value.startswith(("http://", "https://", "//")) or "://" in value:
        fail(f"{label} must be local, got {value}")
    clean = value.removeprefix("./").split("?", 1)[0].split("#", 1)[0]
    target = (root / clean).resolve()
    if root.resolve() not in target.parents and target != root.resolve():
        fail(f"{label} escapes package root: {value}")
    if clean in ("", "."):
        if not target.is_dir():
            fail(f"{label} package root is missing: {value}")
        return target
    if not target.is_file() or target.stat().st_size <= 0:
        fail(f"{label} is missing or empty: {value}")
    return target


def validate(root: Path) -> dict[str, int]:
    root = root.resolve()
    required = ("index.html", "manifest.webmanifest", "sw.js", "js/maplibre-adapter.js",
                "js/navigation.js", "js/osm-graph.js", "vendor/maplibre-gl.js", "vendor/maplibre-gl.css",
                "vendor/pmtiles.js", "vendor/basemaps.js",
                "assets/protomaps/offline-assets.json")
    for item in required:
        local_path(root, item, "required PWA file")

    index = (root / "index.html").read_text(encoding="utf-8")
    manifest = json.loads((root / "manifest.webmanifest").read_text(encoding="utf-8"))
    sw = (root / "sw.js").read_text(encoding="utf-8")
    adapter = (root / "js/maplibre-adapter.js").read_text(encoding="utf-8")
    navigation = (root / "js/navigation.js").read_text(encoding="utf-8")
    osm_graph = (root / "js/osm-graph.js").read_text(encoding="utf-8")

    if manifest.get("start_url") != "./" or manifest.get("display") != "standalone":
        fail("PWA start_url/display must remain relative and standalone")

    for attribute in re.findall(r"(?:src|href)=\"([^\"]+)\"", index):
        if attribute.startswith(("http://", "https://", "//", "data:", "#", "mailto:")):
            fail(f"External or non-local runtime dependency in index.html: {attribute}")
        local_path(root, attribute, "index.html local dependency")

    shell = quoted_array(sw, "SHELL")
    runtime = quoted_array(sw, "REQUIRED_RUNTIME")
    for item in shell + runtime:
        local_path(root, item, "Service Worker precache dependency")

    if "await cache.addAll(SHELL)" not in sw or "await cache.addAll(REQUIRED_RUNTIME)" not in sw:
        fail("Service Worker does not precache both shell and required map runtime")
    if "assets.slice(i, i + 8)" not in sw:
        fail("Offline glyph/sprite assets are not fetched in bounded batches")
    if "function isNetworkOnlyDataRequest(request)" not in sw:
        fail("Service Worker regional data network-only guard is missing")
    if 'fetch(req, { cache: "no-store" })' not in sw:
        fail("Regional data fetch is not configured with no-store")
    if "iphone-navi-shell-v163-offline" not in sw:
        fail("Expected V1.6.3 offline cache namespace is missing")

    assets_path = root / "assets/protomaps/offline-assets.json"
    assets = json.loads(assets_path.read_text(encoding="utf-8"))
    if not isinstance(assets, list) or not assets:
        fail("Offline glyph/sprite manifest must be a non-empty array")
    if len(set(assets)) != len(assets):
        fail("Offline glyph/sprite manifest contains duplicate paths")
    asset_files = [local_path(root, item, "offline glyph/sprite asset") for item in assets]
    fonts = sum("/fonts/" in item for item in assets)
    sprites = sum("/sprites/current/" in item for item in assets)
    if fonts <= 0 or sprites < 4:
        fail("Offline glyph/sprite manifest lacks font ranges or sprite variants")

    if 'fonts/{fontstack}/{range}.pbf' not in adapter:
        fail("MapLibre glyph URL does not resolve to the bundled local font layout")
    if 'sprites/current/dark' not in adapter:
        fail("MapLibre sprite URL does not resolve to bundled sprites/current/dark")
    if 'new pmtiles.FileSource(file)' not in adapter or '"pmtiles://" + file.name' not in adapter:
        fail("MapLibre is not connected to the locally stored PMTiles FileSource")

    if "const nodes = { ...graph.nodes }" in navigation or "adjacency = { ...graph.adjacency }" in navigation:
        fail("Route search still clones the full regional node/adjacency maps")
    if "Object.create(graph.nodes)" not in navigation or "Object.create(graph.adjacency)" not in navigation:
        fail("Route search does not use sparse prototype overlays for virtual nodes")

    if "function buildNodeSpatialIndex(graph)" not in osm_graph or "function buildSegmentIndex(graph)" not in osm_graph:
        fail("OSM spatial indexes are not lazy-built after routing graph conversion")
    if "buildSegmentIndex(graph)" not in osm_graph or "graph.segments = buildSegmentIndex(graph)" not in osm_graph:
        fail("GPS segment index is not built and cached on demand")
    if "buildNodeSpatialIndex(graph)" not in osm_graph or "graph.spatial = buildNodeSpatialIndex(graph)" not in osm_graph:
        fail("Node spatial index is not built and cached on demand")

    return {
        "shell_files": len(shell),
        "map_runtime_files": len(runtime),
        "glyph_sprite_files": len(assets),
        "font_ranges": fonts,
        "sprite_files": sprites,
        "glyph_sprite_bytes": sum(item.stat().st_size for item in asset_files),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    summary = validate(args.root)
    print("PWA package validation: PASS")
    for key, value in summary.items():
        if key.endswith("_bytes"):
            print(f"{key}: {value:,}")
        else:
            print(f"{key}: {value}")


if __name__ == "__main__":
    main()
