  // ---- Offline POI / address search (V1.6.2) ----
  // Normalize both indexed records and queries for Japanese address/name lookup.
  const NAME_KEYS = ["name", "alt_name", "brand", "official_name", "short_name", "old_name", "name:ja", "name:ja-Hira", "name:ja_kana", "operator"];
  const ADDRESS_PARTS = [["province", "addr:province", "addr:state"], ["city", "addr:city"],
    ["district", "addr:suburb", "addr:quarter", "addr:district"], ["place", "addr:place"],
    ["street", "addr:street"], ["house_number", "addr:housenumber"]];
  const searchCache = new WeakMap();
  const NEEDS_REWRITE = /[\u2010-\u2015\u2212\u2043\ufe58\ufe63ー丁番号〒\u30a1-\u30f6-]/;
  function normalizeSearchText(value) {
    let s = typeof value === "string" ? value : (typeof value === "number" && Number.isFinite(value) ? String(value) : "");
    if (!s) return "";
    s = s.normalize("NFKC").toLowerCase();
    if (!NEEDS_REWRITE.test(s)) return s;
    return s
      .replace(/[\u2010-\u2015\u2212\u2043\ufe58\ufe63]/g, "-")
      .replace(/(\d)\s*ー\s*(?=\d)/g, "$1-")
      .replace(/(\d)\s*丁目/g, "$1-").replace(/(\d)\s*番地?/g, "$1-").replace(/(\d)\s*号/g, "$1")
      .replace(/〒/g, "")
      .replace(/[\u30a1-\u30f6]/g, c => String.fromCharCode(c.charCodeAt(0) - 0x60))
      .replace(/-{2,}/g, "-").replace(/-(?=\s|$)/g, "");
  }
  const squash = s => (/\s/.test(s) ? s.replace(/\s+/g, "") : s);
  function field(p, key) {
    const direct = p[key];
    if (typeof direct === "string" || typeof direct === "number") return direct;
    const t = p.tags;
    return t && typeof t === "object" && !Array.isArray(t) ? t[key] : undefined;
  }
  function indexRecord(p) {
    const cached = searchCache.get(p);
    if (cached) return cached;
    const names = [];
    for (const key of NAME_KEYS) {
      const raw = field(p, key);
      if (typeof raw !== "string") continue;
      for (const part of raw.split(";")) {
        const n = squash(normalizeSearchText(part));
        if (n) names.push(n);
      }
    }
    const addrParts = ADDRESS_PARTS.map(keys => {
      for (const key of keys) {
        const v = squash(normalizeSearchText(field(p, key)));
        if (v) return v;
      }
      return "";
    });
    const addr = addrParts.join("");
    const postcodeRaw = squash(normalizeSearchText(field(p, "postcode") ?? field(p, "addr:postcode")));
    const other = [squash(normalizeSearchText(field(p, "category"))), postcodeRaw, postcodeRaw.replace(/-/g, "")].filter(Boolean).join("\n");
    const entry = { names, addr, other, all: names.join("\n") + "\n" + addr + "\n" + other };
    searchCache.set(p, entry);
    return entry;
  }
  function scoreRecord(entry, q, tokens) {
    let best = 0;
    for (const n of entry.names) {
      let s = 0;
      if (n === q) s = 100;
      else if (n.startsWith(q)) s = 80;
      else if (n.includes(q)) s = 60;
      if (s) {
        s += 1 / (2 + Math.abs(n.length - q.length));
        if (s > best) best = s;
      }
    }
    if (best) return best;
    if (entry.addr) {
      if (entry.addr === q) return 55;
      if (entry.addr.startsWith(q)) return 50;
      if (entry.addr.includes(q)) return 45;
    }
    if (entry.other.includes(q)) return 20;
    if (tokens.length > 1 && tokens.every(t => entry.all.includes(t))) return 15;
    return 0;
  }
  function searchName(pois, query, limit = 12) {
    if (!Array.isArray(pois) || typeof query !== "string" || !Number.isFinite(limit) || limit <= 0) return [];
    const resultLimit = Math.min(100, Math.floor(limit));
    if (resultLimit < 1) return [];
    const normalized = normalizeSearchText(query).trim();
    const tokens = normalized.split(/\s+/).filter(Boolean), q = tokens.join("");
    if (!q) return [];
    const scored = [];
    for (let i = 0; i < pois.length; i++) {
      const p = pois[i];
      if (!p || typeof p !== "object") continue;
      const score = scoreRecord(indexRecord(p), q, tokens);
      if (score > 0) scored.push({ p, score, i });
    }
    scored.sort((a, b) => b.score - a.score || a.i - b.i);
    return scored.slice(0, resultLimit).map(x => x.p);
  }
