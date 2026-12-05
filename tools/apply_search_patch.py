#!/usr/bin/env python3
"""Apply Japanese address/POI search improvements to an extracted V1.6.1 app."""
from __future__ import annotations
import argparse, ast, os, tempfile
from pathlib import Path

def write_atomic(path: Path, content: str) -> None:
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(content)
        os.replace(tmp, path)
    except Exception:
        try: os.unlink(tmp)
        except OSError: pass
        raise

def patch(app: Path) -> None:
    target = app / "js/osm-graph.js"
    source = target.read_text(encoding="utf-8")
    marker = "  // ---- Offline POI / address search (V1.6.2) ----"
    begin = "  function searchName("
    export = "  return { toGraph"
    if source.count(export) != 1:
        raise SystemExit("Expected one NaviOSMGraph export anchor")
    end = source.index(export)
    if marker in source:
        start = source.index(marker)
    elif source.count(begin) == 1:
        start = source.index(begin)
    else:
        raise SystemExit("Could not locate a unique searchName function")
    if start >= end:
        raise SystemExit("searchName function is outside the expected export region")
    block = r'''  // ---- Offline POI / address search (V1.6.2) ----
  const NAME_KEYS = ["name", "alt_name", "brand", "official_name", "short_name", "old_name", "name:ja", "name:ja-Hira", "name:ja_kana", "operator"];
  const ADDRESS_PARTS = [["province", "addr:province", "addr:state"], ["city", "addr:city"],
    ["district", "addr:suburb", "addr:quarter", "addr:district"], ["place", "addr:place"],
    ["street", "addr:street"], ["house_number", "addr:housenumber"]];
  const searchCache = new WeakMap();
  function normalizeSearchText(value) {
    let s = typeof value === "string" ? value : (typeof value === "number" && Number.isFinite(value) ? String(value) : "");
    if (!s) return "";
    s = s.normalize("NFKC").toLowerCase();
    return s.replace(/[‐‑‒–—−⁃﹘﹣]/g, "-")
      .replace(/(d)s*ーs*(?=d)/g, "$1-")
      .replace(/(d)s*丁目/g, "$1-").replace(/(d)s*番地?/g, "$1-").replace(/(d)s*号/g, "$1")
      .replace(/〒/g, "").replace(/[ァ-ヶ]/g, c => String.fromCharCode(c.charCodeAt(0) - 0x60))
      .replace(/-{2,}/g, "-").replace(/-(?=s|$)/g, "");
  }
  const compact = s => s.replace(/s+/g, "");
  function field(p, key) {
    const direct = p[key];
    if (typeof direct === "string" || typeof direct === "number") return direct;
    const tags = p.tags;
    return tags && typeof tags === "object" && !Array.isArray(tags) ? tags[key] : undefined;
  }
  function searchIndex(p) {
    const cached = searchCache.get(p);
    if (cached) return cached;
    const names = [];
    for (const key of NAME_KEYS) {
      const raw = field(p, key);
      if (typeof raw !== "string") continue;
      for (const item of raw.split(";")) {
        const n = compact(normalizeSearchText(item));
        if (n) names.push(n);
      }
    }
    const address = ADDRESS_PARTS.map(keys => {
      for (const key of keys) {
        const v = compact(normalizeSearchText(field(p, key)));
        if (v) return v;
      }
      return "";
    }).join("");
    const postcode = compact(normalizeSearchText(field(p, "postcode") ?? field(p, "addr:postcode")));
    const other = [compact(normalizeSearchText(field(p, "category"))), postcode, postcode.replace(/-/g, "")].filter(Boolean).join("
");
    const result = { names, address, other, all: names.join("
") + "
" + address + "
" + other };
    searchCache.set(p, result);
    return result;
  }
  function searchName(pois, query, limit = 12) {
    if (!Array.isArray(pois) || typeof query !== "string" || !Number.isFinite(limit) || limit <= 0) return [];
    const max = Math.min(100, Math.floor(limit));
    if (!max) return [];
    const q = compact(normalizeSearchText(query).trim());
    if (!q) return [];
    const tokens = normalizeSearchText(query).trim().split(/s+/).filter(Boolean);
    const scored = [];
    for (let i = 0; i < pois.length; i++) {
      const p = pois[i];
      if (!p || typeof p !== "object") continue;
      const x = searchIndex(p);
      let score = 0;
      for (const n of x.names) {
        const s = n === q ? 100 : n.startsWith(q) ? 80 : n.includes(q) ? 60 : 0;
        if (s > score) score = s;
      }
      if (!score && x.address) score = x.address === q ? 55 : x.address.startsWith(q) ? 50 : x.address.includes(q) ? 45 : 0;
      if (!score && x.other.includes(q)) score = 20;
      if (!score && tokens.length > 1 && tokens.every(t => x.all.includes(compact(normalizeSearchText(t))))) score = 15;
      if (score) scored.push({ p, score, i });
    }
    scored.sort((a, b) => b.score - a.score || a.i - b.i);
    return scored.slice(0, max).map(x => x.p);
  }
'''
    new_source = source[:start] + block + source[end:]
    ast.parse("pass")  # fail early if the script itself is run under Python with broken syntax
    sw = app / "sw.js"
    sw_source = sw.read_text(encoding="utf-8")
    old_cache = 'const CACHE = "iphone-navi-shell-v16-offline";'
    new_cache = 'const CACHE = "iphone-navi-shell-v162-offline";'
    if new_cache not in sw_source:
        if sw_source.count(old_cache) != 1:
            raise SystemExit("Expected exactly one V1.6.1 Service Worker cache key")
        sw_source = sw_source.replace(old_cache, new_cache, 1)
    # Validate JS syntax before committing files (Node is installed in CI).
    import subprocess
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as f:
        f.write(new_source); temp_js = f.name
    try: subprocess.run(["node", "--check", temp_js], check=True)
    finally: os.unlink(temp_js)
    write_atomic(target, new_source)
    write_atomic(sw, sw_source)
    print("V1.6.2 Japanese search patch applied" if new_source != source else "Search source already current")

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--app-dir", type=Path, required=True)
    patch(p.parse_args().app_dir.resolve())
