#!/usr/bin/env python3
"""Patch the V1.6.1 service worker so regional payloads bypass Cache Storage."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

# Matches both the baseline v16 shell cache and the V1.6.2 v162 cache name.
CACHE_PREFIX = "iphone-navi-shell-v16"
MARKER = "function isNetworkOnlyDataRequest(request)"


def patch_text(source: str) -> str:
    """Return a safely patched service worker; fail closed on unknown source."""
    if MARKER in source:
        required = (
            'url.pathname.includes("/data/regions/")',
            'url.pathname.endsWith("/data/catalog.json")',
            'if (isNetworkOnlyDataRequest(req))',
            'key.startsWith("iphone-navi-shell-v16")',
        )
        missing = [token for token in required if token not in source]
        shell = source.split("const SHELL = [", 1)[-1].split("];", 1)[0]
        if '"./data/catalog.json"' in shell:
            missing.append("catalog removed from static shell")
        if missing:
            raise ValueError("Service Worker patch is partial: " + ", ".join(missing))
        return source

    catalog_sequence = '  "./data/catalog.json", "./js/gps.js"'
    if source.count(catalog_sequence) != 1:
        raise ValueError("Expected exactly one catalog/gps sequence in the Service Worker SHELL")

    activate_filter = "keys.filter(key => key !== CACHE)"
    if source.count(activate_filter) != 1:
        raise ValueError("Expected exactly one Service Worker cache cleanup filter")

    fetch_anchor = (
        'self.addEventListener("fetch", event => {\n'
        '  const req = event.request;\n'
        '  if (req.method !== "GET") return;\n'
        '  event.respondWith((async () => {\n'
        '    const cached = await caches.match(req);'
    )
    if source.count(fetch_anchor) != 1:
        raise ValueError("Expected exactly one known Service Worker fetch handler")

    patched = source.replace(catalog_sequence, '  "./js/gps.js"', 1)
    patched = patched.replace(
        activate_filter,
        'keys.filter(key => key.startsWith("' + CACHE_PREFIX + '") && key !== CACHE)',
        1,
    )

    fetch_replacement = (
        'function isNetworkOnlyDataRequest(request) {\n'
        '  const url = new URL(request.url);\n'
        '  if (url.origin !== self.location.origin) return false;\n'
        '  return url.pathname.includes("/data/regions/") ||\n'
        '    url.pathname.endsWith("/data/catalog.json");\n'
        '}\n\n'
        + fetch_anchor.replace(
            '  event.respondWith((async () => {\n    const cached = await caches.match(req);',
            '  if (isNetworkOnlyDataRequest(req)) {\n'
            '    event.respondWith(fetch(req, { cache: "no-store" }));\n'
            '    return;\n'
            '  }\n'
            '  event.respondWith((async () => {\n    const cached = await caches.match(req);',
        )
    )
    patched = patched.replace(fetch_anchor, fetch_replacement, 1)

    required = (
        MARKER,
        'url.pathname.includes("/data/regions/")',
        'url.pathname.endsWith("/data/catalog.json")',
        'if (isNetworkOnlyDataRequest(req))',
        'fetch(req, { cache: "no-store" })',
        'key.startsWith("' + CACHE_PREFIX + '")',
    )
    missing = [token for token in required if token not in patched]
    shell = patched.split("const SHELL = [", 1)[-1].split("];", 1)[0]
    if '"./data/catalog.json"' in shell:
        missing.append("catalog remains in static shell")
    if missing:
        raise ValueError("Patched Service Worker failed verification: " + ", ".join(missing))
    return patched


def apply_patch(app_dir: Path) -> bool:
    worker = app_dir / "sw.js"
    if not worker.is_file():
        raise FileNotFoundError(f"Service Worker not found: {worker}")
    original = worker.read_text(encoding="utf-8")
    patched = patch_text(original)
    if patched == original:
        return False
    worker.write_text(patched, encoding="utf-8", newline="\n")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", required=True, type=Path)
    args = parser.parse_args()
    changed = apply_patch(args.app_dir)
    print("Service Worker regional-cache isolation " + ("applied" if changed else "already applied"))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
