// Streaming converter: schemaVersion 3 routing JSON (decompressed bytes) -> typed arrays (CSR-like).
// Never builds one giant string: bytes are scanned in chunks, cut at element boundaries, and each batch is
// parsed on its own (nodes by a tiny numeric parser, edges by JSON.parse of a small array).
// Browser-safe (Uint8Array in, typed arrays out). Fail-closed: an unexpected layout throws.
(function (root) {
  "use strict";
  const Q = 34, BS = 92, COMMA = 44, COLON = 58, LB = 123, RB = 125, LS = 91, RS = 93;
  const BLOCK = 262144;

  function concatBytes(parts) { let n = 0; for (const p of parts) n += p.length; const out = new Uint8Array(n); let o = 0; for (const p of parts) { out.set(p, o); o += p.length; } return out; }

  function createV3StreamConverter(options = {}) {
    const NODE_BATCH = options.nodeBatch || 50000, EDGE_BATCH = options.edgeBatch || 30000;
    const progressEvery = options.progressBytes || 33554432, onProgress = typeof options.onProgress === "function" ? options.onProgress : null; let lastReported = 0;
    const decoder = new TextDecoder("utf-8");
    // scanner state
    let depth = 0, inStr = false, esc = false, expectKey = false, lastKey = "", keyStart = -1, keyBytes = [];
    let member = "", count = 0, collectSmall = false;
    let acc = new Uint8Array(1 << 22), accLen = 0;
    const small = {};                       // turnRestrictions / metadata raw bytes
    // nodes
    let nodeCap = 1 << 21, nodeCount = 0;
    let ids = new Float64Array(nodeCap), lon = new Int32Array(nodeCap), lat = new Int32Array(nodeCap);
    // edge blocks
    const blocks = []; let cur = null, curN = 0, edgeCount = 0;
    const names = new Map([[ "", 0 ]]), nameList = [""], highways = new Map(), highwayList = [], ways = new Map();
    let hash = null, hashMask = 0;
    const stats = { batches: 0, scannedBytes: 0 };

    function ensureAcc(extra) { if (accLen + extra > acc.length) { let n = acc.length; while (n < accLen + extra) n *= 2; const b = new Uint8Array(n); b.set(acc.subarray(0, accLen)); acc = b; } }
    function append(chunk, from, to) { if (to > from) { ensureAcc(to - from); acc.set(chunk.subarray(from, to), accLen); accLen += to - from; } }

    function parseNodeBatch() {
      const a = acc, n = accLen; let p = 0;
      const fail = () => { throw new Error("unsupported nodes layout at byte " + p); };
      const lit = s => { for (let k = 0; k < s.length; k++) if (a[p + k] !== s.charCodeAt(k)) fail(); p += s.length; };
      const num = () => {                  // returns value scaled by 1e7 (rounded) as integer
        let neg = false; if (a[p] === 45) { neg = true; p++; }
        let intPart = 0, c;
        while ((c = a[p]) >= 48 && c <= 57) { intPart = intPart * 10 + (c - 48); p++; }
        let frac = 0, digits = 0;
        if (a[p] === 46) { p++; while ((c = a[p]) >= 48 && c <= 57) { if (digits < 9) { frac = frac * 10 + (c - 48); digits++; } p++; } }
        if (a[p] === 101 || a[p] === 69) fail();
        let v = intPart * 1e7 + (digits <= 7 ? frac * Math.pow(10, 7 - digits) : Math.round(frac / Math.pow(10, digits - 7)));
        return neg ? -v : v;
      };
      while (p < n) {
        if (a[p] === COMMA) p++;
        if (a[p] !== Q) fail(); p++;
        let id = 0, c; let any = false;
        while ((c = a[p]) >= 48 && c <= 57) { id = id * 10 + (c - 48); p++; any = true; }
        if (!any) fail(); lit('":{"lon":'); const lo = num(); lit(',"lat":'); const la = num(); lit("}");
        if (nodeCount === nodeCap) { nodeCap *= 2; const i2 = new Float64Array(nodeCap); i2.set(ids); ids = i2; const o2 = new Int32Array(nodeCap); o2.set(lon); lon = o2; const a2 = new Int32Array(nodeCap); a2.set(lat); lat = a2; }
        ids[nodeCount] = id; lon[nodeCount] = lo; lat[nodeCount] = la; nodeCount++;
      }
    }
    function buildHash() {
      let cap = 1; while (cap < nodeCount * 2) cap <<= 1; hashMask = cap - 1; hash = new Int32Array(cap);
      for (let i = 0; i < nodeCount; i++) { let h = hashOf(ids[i]) & hashMask; while (hash[h] !== 0) h = (h + 1) & hashMask; hash[h] = i + 1; }
    }
    function hashOf(id) { const hi = Math.floor(id / 4294967296), lo = id >>> 0; let h = (lo ^ Math.imul(hi, 0x9e3779b1)) | 0; h = Math.imul(h ^ (h >>> 15), 0x85ebca6b); h ^= h >>> 13; return h >>> 0; }
    function lookup(id) { let h = hashOf(id) & hashMask, v; while ((v = hash[h]) !== 0) { if (ids[v - 1] === id) return v - 1; h = (h + 1) & hashMask; } return -1; }
    function newBlock() { return { from: new Uint32Array(BLOCK), to: new Uint32Array(BLOCK), km: new Float32Array(BLOCK), speed: new Float32Array(BLOCK), flags: new Uint8Array(BLOCK),
      hw: new Uint8Array(BLOCK), layer: new Int8Array(BLOCK), name: new Uint32Array(BLOCK), way: new Uint32Array(BLOCK), n: 0 }; }
    function intern(map, list, s) { let v = map.get(s); if (v === undefined) { v = list.length; map.set(s, v); list.push(s); } return v; }
    function parseEdgeBatch() {
      if (!hash) buildHash();
      const arr = JSON.parse("[" + decoder.decode(acc.subarray(0, accLen)) + "]");
      for (const e of arr) {
        if (!cur || cur.n === BLOCK) { cur = newBlock(); blocks.push(cur); }
        const f = lookup(Number(e.from)), t = lookup(Number(e.to));
        if (f < 0 || t < 0) throw new Error("edge references an unknown node");
        const i = cur.n++;
        cur.from[i] = f; cur.to[i] = t; cur.km[i] = e.km; cur.speed[i] = Number(e.speed);
        cur.flags[i] = (e.toll ? 1 : 0) | ((e.bridge && e.bridge !== "no") ? 2 : 0) | ((e.tunnel && e.tunnel !== "no") ? 4 : 0);
        cur.hw[i] = intern(highways, highwayList, String(e.highway || ""));
        cur.layer[i] = e.layer === undefined || e.layer === null || e.layer === "" ? 0 : (parseInt(e.layer, 10) || 0);
        cur.name[i] = e.name ? intern(names, nameList, String(e.name)) : 0;
        let w = ways.get(e.way_id); if (w === undefined) { w = ways.size; ways.set(e.way_id, w); } cur.way[i] = w;
        edgeCount++;
      }
      stats.batches++;
    }
    function flushBatch() { if (accLen === 0) return; if (member === "nodes") parseNodeBatch(); else if (member === "edges") parseEdgeBatch(); accLen = 0; }

    function push(chunk) {
      stats.scannedBytes += chunk.length;
      let lastCut = 0; const n = chunk.length;
      for (let i = 0; i < n; i++) {
        const c = chunk[i];
        if (inStr) {
          if (esc) { esc = false; if (depth === 1 && expectKey) keyBytes.push(c); continue; }
          if (c === BS) { esc = true; if (depth === 1 && expectKey) keyBytes.push(c); continue; }
          if (c === Q) {
            inStr = false;
            if (depth === 1 && expectKey) { lastKey = decoder.decode(Uint8Array.from(keyBytes)); keyBytes = []; }
            continue;
          }
          if (depth === 1 && expectKey) keyBytes.push(c);
          continue;
        }
        if (c === Q) { inStr = true; continue; }
        if (c === COLON) { if (depth === 1) expectKey = false; continue; }
        if (c === LB || c === LS) {
          depth++;
          if (depth === 1) expectKey = true;
          else if (depth === 2 && !member) {
            if (lastKey === "nodes" && c === LB) { member = "nodes"; lastCut = i + 1; accLen = 0; count = 0; }
            else if (lastKey === "edges" && c === LS) { member = "edges"; lastCut = i + 1; accLen = 0; count = 0; }
            else { member = "small:" + lastKey; collectSmall = true; small[lastKey] = []; lastCut = i; }
          }
          continue;
        }
        if (c === RB || c === RS) {
          depth--;
          if (depth === 1 && member) {
            if (member === "nodes" || member === "edges") { append(chunk, lastCut, i); flushBatch(); lastCut = i + 1; }
            else { small[lastKey].push(chunk.slice(lastCut, i + 1)); collectSmall = false; lastCut = i + 1; }
            member = ""; expectKey = true;
          }
          continue;
        }
        if (c === COMMA) {
          if (depth === 1) { expectKey = true; keyBytes = []; }
          else if (depth === 2 && (member === "nodes" || member === "edges")) {
            count++;
            if (count % (member === "nodes" ? NODE_BATCH : EDGE_BATCH) === 0) { append(chunk, lastCut, i); flushBatch(); lastCut = i + 1; }
          }
        }
      }
      if (member === "nodes" || member === "edges") append(chunk, lastCut, n);
      else if (collectSmall && member) { small[lastKey].push(chunk.slice(lastCut, n)); }
      // Report after scanning this chunk so byte and record counters share a boundary.
      if (onProgress && stats.scannedBytes - lastReported >= progressEvery) {
        lastReported = stats.scannedBytes;
        onProgress({ expandedBytes: stats.scannedBytes, nodes: nodeCount, edges: edgeCount });
      }
    }

    function finish() {
      if (depth !== 0 || inStr) throw new Error("unexpected end of stream (truncated data)");
      const N = nodeCount, M = edgeCount;
      const start = new Uint32Array(N + 1);
      for (const b of blocks) for (let i = 0; i < b.n; i++) start[b.from[i] + 1]++;
      for (let i = 0; i < N; i++) start[i + 1] += start[i];
      const pos = start.slice(0, N);
      const out = { edgeTo: new Uint32Array(M), km: new Float32Array(M), speed: new Float32Array(M), flags: new Uint8Array(M), highway: new Uint8Array(M),
        layer: new Int8Array(M), name: new Uint32Array(M), way: new Uint32Array(M) };
      for (const b of blocks) for (let i = 0; i < b.n; i++) { const j = pos[b.from[i]]++; out.edgeTo[j] = b.to[i]; out.km[j] = b.km[i]; out.speed[j] = b.speed[i]; out.flags[j] = b.flags[i];
        out.highway[j] = b.hw[i]; out.layer[j] = b.layer[i]; out.name[j] = b.name[i]; out.way[j] = b.way[i]; }
      blocks.length = 0;
      const parsed = {}; for (const k of Object.keys(small)) parsed[k] = JSON.parse(decoder.decode(concatBytes(small[k])));
      return { nodeCount: N, edgeCount: M, nodeIds: ids.subarray(0, N), lon: lon.subarray(0, N), lat: lat.subarray(0, N), edgeStart: start, ...out,
        names: nameList, highways: highwayList, wayCount: ways.size, turnRestrictions: parsed.turnRestrictions || [], metadata: parsed.metadata || {}, stats };
    }
    return { push, finish };
  }
  const api = { createV3StreamConverter };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.NaviV3Stream = api;
})(typeof window !== "undefined" ? window : globalThis);