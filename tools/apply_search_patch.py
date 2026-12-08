#!/usr/bin/env python3
"""Apply Japanese address/POI search improvements to an extracted V1.6.1 app."""
from __future__ import annotations

import argparse
import os
import subprocess
import stat
import tempfile
from pathlib import Path


def write_atomic(path: Path, content: str) -> None:
    # mkstemp creates mode 0600. Preserve the existing target mode so replacing
    # a readable app asset cannot silently make it private to the build user.
    try:
        original_mode = stat.S_IMODE(path.stat().st_mode)
    except FileNotFoundError:
        original_mode = 0o644

    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(content)
        os.chmod(tmp, original_mode)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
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

    if source.count(marker) == 1:
        start = source.index(marker)
    elif marker not in source and source.count(begin) == 1:
        start = source.index(begin)
    else:
        raise SystemExit("Could not locate a unique searchName region")
    if start >= end:
        raise SystemExit("searchName region is outside the expected export region")

    block = r'''  // ---- Offline POI / address search (V1.6.2) ----
  const NAME_KEYS = ["name", "alt_name", "brand", "official_name", "short_name", "old_name", "name:ja", "name:ja-Hira", "name:ja_kana", "operator"];
  const ADDRESS_PARTS = [
    ["province", "addr:province", "addr:state"],
    ["city", "addr:city"],
    ["district", "addr:suburb", "addr:quarter", "addr:district"],
    ["place", "addr:place"],
    ["street", "addr:street"],
    ["house_number", "addr:housenumber"]
  ];
  const searchCache = new WeakMap();

  function normalizeSearchText(value) {
    let s = typeof value === "string"
      ? value
      : (typeof value === "number" && Number.isFinite(value) ? String(value) : "");
    if (!s) return "";
    s = s.normalize("NFKC").toLowerCase();
    return s
      .replace(/[‐‑‒–—−⁃﹘﹣]/g, "-")
      .replace(/(\d)\s*ー\s*(?=\d)/g, "$1-")
      .replace(/(\d)\s*丁目/g, "$1-")
      .replace(/(\d)\s*番地?/g, "$1-")
      .replace(/(\d)\s*号/g, "$1")
      .replace(/〒/g, "")
      .replace(/[ァ-ヶ]/g, c => String.fromCharCode(c.charCodeAt(0) - 0x60))
      .replace(/-{2,}/g, "-")
      .replace(/-(?=\s|$)/g, "");
  }

  const compact = value => value.replace(/\s+/g, "");

  function field(record, key) {
    const direct = record[key];
    if (typeof direct === "string" || typeof direct === "number") return direct;
    const tags = record.tags;
    return tags && typeof tags === "object" && !Array.isArray(tags) ? tags[key] : undefined;
  }

  function searchIndex(record) {
    const cached = searchCache.get(record);
    if (cached) return cached;

    const names = [];
    for (const key of NAME_KEYS) {
      const raw = field(record, key);
      if (typeof raw !== "string") continue;
      for (const item of raw.split(";")) {
        const name = compact(normalizeSearchText(item));
        if (name) names.push(name);
      }
    }

    const address = ADDRESS_PARTS.map(keys => {
      for (const key of keys) {
        const value = compact(normalizeSearchText(field(record, key)));
        if (value) return value;
      }
      return "";
    }).join("");

    const postcode = compact(normalizeSearchText(
      field(record, "postcode") ?? field(record, "addr:postcode")
    ));
    const other = [
      compact(normalizeSearchText(field(record, "category"))),
      postcode,
      postcode.replace(/-/g, "")
    ].filter(Boolean).join("\n");

    const result = {
      names,
      address,
      other,
      all: names.join("\n") + "\n" + address + "\n" + other
    };
    searchCache.set(record, result);
    return result;
  }

  function searchName(pois, query, limit = 12) {
    if (!Array.isArray(pois) || typeof query !== "string" ||
        !Number.isFinite(limit) || limit <= 0) return [];

    const max = Math.min(100, Math.floor(limit));
    if (!max) return [];

    const normalizedQuery = normalizeSearchText(query).trim();
    const q = compact(normalizedQuery);
    if (!q) return [];

    const tokens = normalizedQuery.split(/\s+/).filter(Boolean);
    const scored = [];

    for (let i = 0; i < pois.length; i++) {
      const record = pois[i];
      if (!record || typeof record !== "object") continue;

      const indexed = searchIndex(record);
      let score = 0;

      for (const name of indexed.names) {
        const candidate = name === q ? 100
          : name.startsWith(q) ? 80
          : name.includes(q) ? 60 : 0;
        if (candidate > score) score = candidate;
      }

      if (!score && indexed.address) {
        score = indexed.address === q ? 55
          : indexed.address.startsWith(q) ? 50
          : indexed.address.includes(q) ? 45 : 0;
      }
      if (!score && indexed.other.includes(q)) score = 20;
      if (!score && tokens.length > 1 &&
          tokens.every(token => indexed.all.includes(compact(normalizeSearchText(token))))) {
        score = 15;
      }

      if (score) scored.push({ record, score, index: i });
    }

    scored.sort((a, b) => b.score - a.score || a.index - b.index);
    return scored.slice(0, max).map(item => item.record);
  }
'''
    new_source = source[:start] + block + source[end:]

    sw = app / "sw.js"
    sw_source = sw.read_text(encoding="utf-8")
    old_cache = 'const CACHE = "iphone-navi-shell-v16-offline";'
    new_cache = 'const CACHE = "iphone-navi-shell-v162-offline";'

    if new_cache not in sw_source:
        if sw_source.count(old_cache) != 1:
            raise SystemExit("Expected exactly one V1.6.1 Service Worker cache key")
        sw_source = sw_source.replace(old_cache, new_cache, 1)

    # Validate generated JavaScript before changing either source file.
    with tempfile.NamedTemporaryFile(
        "w", suffix=".js", encoding="utf-8", delete=False
    ) as stream:
        stream.write(new_source)
        temp_js = stream.name
    try:
        subprocess.run(["node", "--check", temp_js], check=True)
    finally:
        os.unlink(temp_js)

    write_atomic(target, new_source)
    write_atomic(sw, sw_source)
    print(
        "V1.6.2 Japanese search patch applied"
        if new_source != source
        else "Search source already current"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", type=Path, required=True)
    patch(parser.parse_args().app_dir.resolve())
