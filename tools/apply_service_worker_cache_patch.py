#!/usr/bin/env python3
"""Patch the V1.6.1 service worker to isolate regional data from Cache Storage."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

# Matches both baseline v16 and V1.6.2 v162 shell-cache namespaces.
CACHE_PREFIX = "iphone-navi-shell-v16"
MARKER = "function isNetworkOnlyDataRequest(request)"


def patch_text(source: str) -> str:
    """Return a safely patched service worker; fail closed on unknown source."""
    if MARKER in source:
        required = (
            'url.pathname.includes("/data/regions/")',
            'url.pathname.endsWith("/data/catalog.json")',
            'if (isNetworkOnlyDataRequest(req))',
            'key.startsWith("' + CACHE_PREFIX + '")',
            'const CACHE = "iphone-navi-shell-v163-offline";',
            'currentRequests.filter(isNetworkOnlyDataRequest)',
            'currentCache.delete(request)',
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

    cache_names = (
        'const CACHE = "iphone-navi-shell-v16-offline";',
        'const CACHE = "iphone-navi-shell-v162-offline";',
    )
    existing_cache_names = [name for name in cache_names if source.count(name) == 1]
    if len(existing_cache_names) != 1:
        raise ValueError("Expected exactly one supported v16/v162 app-shell cache name")

    activate_anchor = (
        'self.addEventListener("activate", event => event.waitUntil(\n'
        '  caches.keys()\n'
        '    .then(keys => Promise.all(keys.filter(key => key !== CACHE).map(key => caches.delete(key))))\n'
        '    .then(() => self.clients.claim())\n'
        '));'
    )
    if source.count(activate_anchor) != 1:
        raise ValueError("Expected exactly one known Service Worker activate handler")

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
    patched = patched.replace(existing_cache_names[0], 'const CACHE = "iphone-navi-shell-v163-offline";', 1)

    activate_replacement = (
        'self.addEventListener("activate", event => event.waitUntil((async () => {\n'
        '  const keys = await caches.keys();\n'
        '  await Promise.all(keys.filter(key => key.startsWith("' + CACHE_PREFIX + '") && key !== CACHE)\n'
        '    .map(key => caches.delete(key)));\n'
        '  const currentCache = await caches.open(CACHE);\n'
        '  const currentRequests = await currentCache.keys();\n'
        '  await Promise.all(currentRequests.filter(isNetworkOnlyDataRequest)\n'
        '    .map(request => currentCache.delete(request)));\n'
        '  await self.clients.claim();\n'
        '})()));'
    )
    patched = patched.replace(activate_anchor, activate_replacement, 1)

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
        'const CACHE = "iphone-navi-shell-v163-offline";',
        'currentRequests.filter(isNetworkOnlyDataRequest)',
        'currentCache.delete(request)',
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
