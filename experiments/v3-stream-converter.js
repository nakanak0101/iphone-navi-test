// Experimental schema-v3 streaming converter.
// This module uses browser-standard APIs only. It deliberately does not call
// Response.text(), JSON.parse() on the complete document, Buffer, or Node APIs.
// Contract: the deterministic schema-v3 property order emitted by the current
// Chiba collector. Unexpected shapes and unresolved graph references fail closed.
(function (root) {
  "use strict";

  const Q = 34, BS = 92, COMMA = 44, COLON = 58, LB = 123, RB = 125, LS = 91, RS = 93;
  const BLOCK = 262144;
  const WS = new Set([9, 10, 13, 32]);

  function concatBytes(parts) {
    let size = 0;
    for (const part of parts) size += part.byteLength;
    const joined = new Uint8Array(size);
    let offset = 0;
    for (const part of parts) {
      joined.set(part, offset);
      offset += part.byteLength;
    }
    return joined;
  }

  function createV3StreamConverter(options = {}) {
    const NODE_BATCH = options.nodeBatch || 50000;
    const EDGE_BATCH = options.edgeBatch || 30000;
    if (!Number.isSafeInteger(NODE_BATCH) || NODE_BATCH < 1 ||
        !Number.isSafeInteger(EDGE_BATCH) || EDGE_BATCH < 1) {
      throw new RangeError("batch sizes must be positive safe integers");
    }

    const decoder = new TextDecoder("utf-8", { fatal: true });
    let depth = 0, inStr = false, esc = false, expectKey = false, lastKey = "";
    let keyBytes = [], member = "", count = 0, collectSmall = false;
    let acc = new Uint8Array(1 << 22), accLen = 0;
    const small = Object.create(null);

    let nodeCap = 1 << 21, nodeCount = 0;
    let ids = new Float64Array(nodeCap), lon = new Int32Array(nodeCap), lat = new Int32Array(nodeCap);
    let hash = null, hashMask = 0;

    const blocks = [];
    let cur = null, edgeCount = 0;
    // NAVICSR1 reserves way index 0. The same external way ID may be
    // represented as a JSON string, so keys are normalized to strings.
    const ways = new Map([["0", 0]]), names = new Map([["", 0]]), highways = new Map([["", 0]]);
    const nameList = [""], highwayList = [""];
    const stats = { batches: 0, scannedBytes: 0, nodeCount: 0, edgeCount: 0 };

    function ensureAcc(extra) {
      if (accLen + extra <= acc.length) return;
      let size = acc.length;
      while (size < accLen + extra) size *= 2;
      const next = new Uint8Array(size);
      next.set(acc.subarray(0, accLen));
      acc = next;
    }

    function append(chunk, from, to) {
      if (to <= from) return;
      ensureAcc(to - from);
      acc.set(chunk.subarray(from, to), accLen);
      accLen += to - from;
    }

    function skipWs(bytes, length, at) {
      while (at < length && WS.has(bytes[at])) at++;
      return at;
    }

    function parseNodeBatch() {
      const bytes = acc, length = accLen;
      let p = 0;
      const fail = () => { throw new Error("unsupported nodes layout at byte " + p); };
      const lit = text => {
        for (let k = 0; k < text.length; k++) if (bytes[p + k] !== text.charCodeAt(k)) fail();
        p += text.length;
      };
      const numberE7 = () => {
        const start = p;
        let negative = false;
        if (bytes[p] === 45) { negative = true; p++; }
        let integer = 0, c, integerDigits = 0;
        while ((c = bytes[p]) >= 48 && c <= 57) {
          integer = integer * 10 + c - 48; p++; integerDigits++;
        }
        if (!integerDigits) fail();
        let fraction = 0, fractionDigits = 0;
        if (bytes[p] === 46) {
          p++;
          while ((c = bytes[p]) >= 48 && c <= 57) {
            // Coordinates are expected to be ordinary JSON decimals. More
            // than 12 fractional digits are rejected rather than rounded
            // silently by a lossy bespoke parser.
            if (fractionDigits >= 12) fail();
            fraction = fraction * 10 + c - 48;
            fractionDigits++; p++;
          }
          if (!fractionDigits) fail();
        }
        // Exponent notation is valid JSON, but not emitted by our pinned
        // schema-v3 collector. Reject it until exact E7 conversion is tested.
        if (bytes[p] === 101 || bytes[p] === 69) fail();
        const value = integer + (fractionDigits ? fraction / Math.pow(10, fractionDigits) : 0);
        const signed = negative ? -value : value;
        const scaled = Math.floor(signed * 1e7 + 0.5);
        if (!Number.isSafeInteger(scaled) || scaled < -2147483648 || scaled > 2147483647) fail();
        if (p <= start) fail();
        return scaled;
      };

      while ((p = skipWs(bytes, length, p)) < length) {
        if (bytes[p] === COMMA) { p++; continue; }
        if (bytes[p] !== Q) fail();
        p++;
        let id = 0, c, digits = 0;
        while ((c = bytes[p]) >= 48 && c <= 57) {
          id = id * 10 + c - 48; p++; digits++;
          if (!Number.isSafeInteger(id)) fail();
        }
        if (!digits) fail();
        lit('":{"lon":');
        const longitude = numberE7();
        lit(',"lat":');
        const latitude = numberE7();
        lit("}");
        if (nodeCount === nodeCap) {
          nodeCap *= 2;
          if (!Number.isSafeInteger(nodeCap) || nodeCap > 0x7fffffff) {
            throw new RangeError("node count exceeds typed-array index range");
          }
          const nextIds = new Float64Array(nodeCap); nextIds.set(ids); ids = nextIds;
          const nextLon = new Int32Array(nodeCap); nextLon.set(lon); lon = nextLon;
          const nextLat = new Int32Array(nodeCap); nextLat.set(lat); lat = nextLat;
        }
        ids[nodeCount] = id;
        lon[nodeCount] = longitude;
        lat[nodeCount] = latitude;
        nodeCount++;
      }
    }

    function hashOf(id) {
      if (!Number.isSafeInteger(id) || id < 0) throw new Error("node ID is outside the safe integer range");
      const hi = Math.floor(id / 4294967296), lo = id >>> 0;
      let h = (lo ^ Math.imul(hi, 0x9e3779b1)) | 0;
      h = Math.imul(h ^ (h >>> 15), 0x85ebca6b);
      h ^= h >>> 13;
      return h >>> 0;
    }

    function buildHash() {
      let capacity = 1;
      while (capacity < nodeCount * 2) {
        capacity *= 2;
        if (capacity > 0x40000000) throw new RangeError("node hash table is too large");
      }
      hashMask = capacity - 1;
      hash = new Int32Array(capacity);
      for (let i = 0; i < nodeCount; i++) {
        let slot = hashOf(ids[i]) & hashMask;
        while (hash[slot] !== 0) {
          if (ids[hash[slot] - 1] === ids[i]) throw new Error("duplicate node ID");
          slot = (slot + 1) & hashMask;
        }
        hash[slot] = i + 1;
      }
    }

    function lookup(id) {
      if (!hash) throw new Error("node lookup requested before node table was built");
      let slot = hashOf(id) & hashMask, value;
      while ((value = hash[slot]) !== 0) {
        if (ids[value - 1] === id) return value - 1;
        slot = (slot + 1) & hashMask;
      }
      return -1;
    }

    function newBlock() {
      return {
        from: new Uint32Array(BLOCK), to: new Uint32Array(BLOCK),
        km: new Float32Array(BLOCK), speed: new Float32Array(BLOCK),
        flags: new Uint8Array(BLOCK), highway: new Uint8Array(BLOCK),
        layer: new Int8Array(BLOCK), name: new Uint32Array(BLOCK),
        way: new Uint32Array(BLOCK), count: 0
      };
    }

    function intern(map, list, value) {
      let index = map.get(value);
      if (index === undefined) {
        index = list.length;
        if (index > 0xffffffff) throw new RangeError("dictionary index overflow");
        map.set(value, index);
        list.push(value);
      }
      return index;
    }

    function parseEdgeBatch() {
      if (!hash) buildHash();
      const text = decoder.decode(acc.subarray(0, accLen));
      const rows = JSON.parse("[" + text + "]");
      for (const edge of rows) {
        if (!edge || typeof edge !== "object") throw new Error("invalid edge record");
        const fromId = Number(edge.from), toId = Number(edge.to);
        const from = lookup(fromId), to = lookup(toId);
        if (from < 0 || to < 0) throw new Error("edge references an unknown node");
        if (!Number.isFinite(edge.km) || edge.km <= 0) throw new Error("invalid edge length");
        if (edge.way_id === undefined || !/^\d+$/.test(String(edge.way_id))) {
          throw new Error("edge has an invalid way_id");
        }
        if (!cur || cur.count === BLOCK) {
          cur = newBlock();
          blocks.push(cur);
        }
        const at = cur.count++;
        cur.from[at] = from;
        cur.to[at] = to;
        cur.km[at] = edge.km;
        const speed = Number(edge.speed);
        cur.speed[at] = Number.isFinite(speed) && speed > 0 ? speed : 25;
        cur.flags[at] = (edge.toll ? 1 : 0) |
          ((edge.bridge && edge.bridge !== "no") ? 2 : 0) |
          ((edge.tunnel && edge.tunnel !== "no") ? 4 : 0);
        cur.highway[at] = intern(highways, highwayList, String(edge.highway || ""));
        const layerText = edge.layer === undefined || edge.layer === null ? "" : String(edge.layer);
        const layer = layerText === "" ? 0 : Number(layerText);
        if (!Number.isInteger(layer) || layer < -128 || layer > 127) {
          throw new Error("edge layer is outside Int8 range");
        }
        cur.layer[at] = layer;
        cur.name[at] = edge.name ? intern(names, nameList, String(edge.name)) : 0;
        const wayId = String(edge.way_id);
        let wayIndex = ways.get(wayId);
        if (wayIndex === undefined) {
          wayIndex = ways.size;
          if (wayIndex > 0xffffffff) throw new RangeError("way index overflow");
          ways.set(wayId, wayIndex);
        }
        cur.way[at] = wayIndex;
        edgeCount++;
      }
      stats.batches++;
    }

    function flushBatch() {
      if (accLen === 0) return;
      if (member === "nodes") parseNodeBatch();
      else if (member === "edges") parseEdgeBatch();
      accLen = 0;
    }

    function push(chunk) {
      if (!(chunk instanceof Uint8Array)) throw new TypeError("push expects Uint8Array chunks");
      stats.scannedBytes += chunk.byteLength;
      let lastCut = 0;
      for (let i = 0; i < chunk.length; i++) {
        const c = chunk[i];
        if (inStr) {
          if (esc) {
            esc = false;
            if (depth === 1 && expectKey) keyBytes.push(c);
            continue;
          }
          if (c === BS) {
            esc = true;
            if (depth === 1 && expectKey) keyBytes.push(c);
            continue;
          }
          if (c === Q) {
            inStr = false;
            if (depth === 1 && expectKey) {
              lastKey = decoder.decode(Uint8Array.from(keyBytes));
              keyBytes = [];
            }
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
            if (lastKey === "nodes" && c === LB) {
              member = "nodes"; lastCut = i + 1; accLen = 0; count = 0;
            } else if (lastKey === "edges" && c === LS) {
              member = "edges"; lastCut = i + 1; accLen = 0; count = 0;
            } else {
              member = "small:" + lastKey;
              collectSmall = true;
              small[lastKey] = [];
              lastCut = i;
            }
          }
          continue;
        }
        if (c === RB || c === RS) {
          depth--;
          if (depth < 0) throw new Error("unexpected closing JSON delimiter");
          if (depth === 1 && member) {
            if (member === "nodes" || member === "edges") {
              append(chunk, lastCut, i);
              flushBatch();
              lastCut = i + 1;
            } else {
              small[lastKey].push(chunk.slice(lastCut, i + 1));
              collectSmall = false;
              lastCut = i + 1;
            }
            member = "";
            expectKey = true;
          }
          continue;
        }
        if (c === COMMA) {
          if (depth === 1) { expectKey = true; keyBytes = []; }
          else if (depth === 2 && (member === "nodes" || member === "edges")) {
            count++;
            const batchSize = member === "nodes" ? NODE_BATCH : EDGE_BATCH;
            if (count % batchSize === 0) {
              append(chunk, lastCut, i);
              flushBatch();
              lastCut = i + 1;
            }
          }
        }
      }
      if (member === "nodes" || member === "edges") append(chunk, lastCut, chunk.length);
      else if (collectSmall && member) small[lastKey].push(chunk.slice(lastCut));
    }

    function finish() {
      if (depth !== 0 || inStr || member) throw new Error("unexpected end of stream (truncated data)");
      if (!nodeCount || !edgeCount) throw new Error("routing graph has no nodes or edges");
      if (!hash) buildHash();

      const nodeOffsets = new Uint32Array(nodeCount + 1);
      for (const block of blocks) {
        for (let i = 0; i < block.count; i++) nodeOffsets[block.from[i] + 1]++;
      }
      for (let i = 0; i < nodeCount; i++) nodeOffsets[i + 1] += nodeOffsets[i];
      if (nodeOffsets[nodeCount] !== edgeCount) throw new Error("CSR offsets do not equal edge count");

      const cursor = nodeOffsets.slice(0, nodeCount);
      const edgeTo = new Uint32Array(edgeCount), km = new Float32Array(edgeCount);
      const speed = new Float32Array(edgeCount), flags = new Uint8Array(edgeCount);
      const highway = new Uint8Array(edgeCount), layer = new Int8Array(edgeCount);
      const name = new Uint32Array(edgeCount), way = new Uint32Array(edgeCount);
      for (const block of blocks) {
        for (let i = 0; i < block.count; i++) {
          const at = cursor[block.from[i]]++;
          edgeTo[at] = block.to[i];
          km[at] = block.km[i];
          speed[at] = block.speed[i];
          flags[at] = block.flags[i];
          highway[at] = block.highway[i];
          layer[at] = block.layer[i];
          name[at] = block.name[i];
          way[at] = block.way[i];
        }
      }
      for (let i = 0; i < nodeCount; i++) {
        if (cursor[i] !== nodeOffsets[i + 1]) throw new Error("CSR edge fill cursor mismatch");
      }

      const parsedSmall = Object.create(null);
      for (const key of Object.keys(small)) {
        parsedSmall[key] = JSON.parse(decoder.decode(concatBytes(small[key])));
        delete small[key];
      }

      const restrictions = parsedSmall.turnRestrictions || [];
      if (!Array.isArray(restrictions)) throw new Error("turnRestrictions must be an array");
      const rows = [], skipped = { viaNodeMissing: 0, fromWayMissing: 0, toWayMissing: 0, unsupported: 0 };
      for (const item of restrictions) {
        if (!item || typeof item !== "object" || (item.kind !== "no" && item.kind !== "only")) {
          skipped.unsupported++;
          continue;
        }
        const via = lookup(Number(item.viaNode));
        const fromWay = ways.get(String(item.fromWay));
        const toWay = ways.get(String(item.toWay));
        if (via < 0 || fromWay === undefined || toWay === undefined) {
          if (via < 0) skipped.viaNodeMissing++;
          if (fromWay === undefined) skipped.fromWayMissing++;
          if (toWay === undefined) skipped.toWayMissing++;
          continue;
        }
        rows.push({
          via, fromWay, toWay,
          kind: item.kind === "only" ? 1 : 0,
          uturn: String(item.restriction || "").endsWith("u_turn") ? 1 : 0
        });
      }
      rows.sort((a, b) => a.via - b.via);
      const restricted = [];
      for (const row of rows) {
        if (restricted.length === 0 || restricted[restricted.length - 1] !== row.via) restricted.push(row.via);
      }
      const restrictionNodeIds = Uint32Array.from(restricted);
      const restrictionOffsets = new Uint32Array(restricted.length + 1);
      let rowCursor = 0;
      for (let i = 0; i < restricted.length; i++) {
        restrictionOffsets[i] = rowCursor;
        while (rowCursor < rows.length && rows[rowCursor].via === restricted[i]) rowCursor++;
      }
      restrictionOffsets[restricted.length] = rowCursor;
      const restrictionFromWay = new Uint32Array(rows.length);
      const restrictionToWay = new Uint32Array(rows.length);
      const restrictionKind = new Uint8Array(rows.length);
      const restrictionUTurn = new Uint8Array(rows.length);
      for (let i = 0; i < rows.length; i++) {
        restrictionFromWay[i] = rows[i].fromWay;
        restrictionToWay[i] = rows[i].toWay;
        restrictionKind[i] = rows[i].kind;
        restrictionUTurn[i] = rows[i].uturn;
      }

      const result = {
        nodeCount, edgeCount, wayCount: ways.size,
        nodeIds: ids.subarray(0, nodeCount),
        lon: lon.subarray(0, nodeCount), lat: lat.subarray(0, nodeCount), edgeStart: nodeOffsets,
        edgeTo, km, speed, flags, highway, layer, name, way,
        names: nameList, highways: highwayList,
        restrictionNodeIds, restrictionOffsets, restrictionFromWay,
        restrictionToWay, restrictionKind, restrictionUTurn,
        turnRestrictionStats: {
          seen: restrictions.length, compiled: rows.length, skipped
        },
        metadata: parsedSmall.metadata || {},
        stats
      };
      stats.nodeCount = nodeCount;
      stats.edgeCount = edgeCount;

      // Drop converter-only references. The returned graph owns only the
      // completed arrays and string dictionaries.
      blocks.length = 0;
      cur = null;
      hash = null;
      ways.clear();
      names.clear();
      highways.clear();
      ids = lon = lat = null;
      acc = new Uint8Array(0);
      return result;
    }

    return { push, finish };
  }

  const api = { createV3StreamConverter };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.NaviV3Stream = api;
})(typeof window !== "undefined" ? window : globalThis);
