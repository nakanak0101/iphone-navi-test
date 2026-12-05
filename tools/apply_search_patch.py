#!/usr/bin/env python3
"""Apply the V1.6.2 offline search improvement to js/osm-graph.js.

Usage: apply_search_patch.py <app_dir>
The patch is idempotent and fails closed when source anchors are absent or ambiguous.
"""
import os
import sys
import tempfile

MARKER = "  // ---- Offline POI / address search (V1.6.2) ----"
OLD_START = "  function searchName("
END_ANCHOR = "  return { toGraph"
SW_OLD = 'const CACHE = "iphone-navi-shell-v16-offline";'
SW_NEW = 'const CACHE = "iphone-navi-shell-v162-offline";'


def patch_sw(source: str) -> str:
    if source.count(SW_NEW) == 1 and SW_OLD not in source:
        return source
    if source.count(SW_OLD) != 1:
        raise SystemExit("expected exactly one service-worker cache name in sw.js")
    return source.replace(SW_OLD, SW_NEW)


def write_atomic(target: str, text: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(target), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(tmp, target)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def patch_text(source: str, block: str) -> str:
    if not block.startswith(MARKER) or "function searchName(" not in block:
        raise SystemExit("search block is malformed")
    if source.count(END_ANCHOR) != 1:
        raise SystemExit("expected exactly one export anchor in osm-graph.js")
    end = source.index(END_ANCHOR)
    if source.count(MARKER) == 1:
        start = source.index(MARKER)
    elif source.count(MARKER) == 0 and source.count(OLD_START) == 1:
        start = source.index(OLD_START)
    else:
        raise SystemExit("cannot locate a unique searchName region")
    if start >= end:
        raise SystemExit("searchName region is after the export anchor")
    if not block.endswith("\n"):
        block += "\n"
    return source[:start] + block + source[end:]


def main(argv):
    if len(argv) != 2:
        raise SystemExit(__doc__)
    app_dir = argv[1]
    js_path = os.path.join(app_dir, "js", "osm-graph.js")
    sw_path = os.path.join(app_dir, "sw.js")
    block_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "search_v162.js")
    read = lambda p: open(p, encoding="utf-8", newline="").read()
    js_src, sw_src, block = read(js_path), read(sw_path), read(block_path)
    # Compute both outputs before writing either file.
    js_new, sw_new = patch_text(js_src, block), patch_sw(sw_src)
    changed = []
    if js_new != js_src:
        write_atomic(js_path, js_new)
        changed.append("js/osm-graph.js")
    if sw_new != sw_src:
        write_atomic(sw_path, sw_new)
        changed.append("sw.js")
    print("patched: " + ", ".join(changed) if changed else "already up to date")


if __name__ == "__main__":
    main(sys.argv)
