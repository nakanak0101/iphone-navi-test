"use strict";

const fs = require("node:fs");
const zlib = require("node:zlib");
const vm = require("node:vm");
const { StringDecoder } = require("node:string_decoder");
const assert = require("node:assert/strict");

const appDir = process.argv[2];
const routingPath = process.argv[3];
const reportPath = process.argv[4];
if (!appDir || !routingPath || !reportPath) {
  throw new Error("Usage: node --expose-gc graph-memory-real-chiba.js <app-dir> <routing.json.gz> <build-report.json>");
}
if (!global.gc) throw new Error("Run with --expose-gc");

function mem(label) {
  const m = process.memoryUsage();
  const mib = n => Number((n / 1024 / 1024).toFixed(1));
  return {
    stage: label,
    rssMiB: mib(m.rss),
    heapUsedMiB: mib(m.heapUsed),
    heapTotalMiB: mib(m.heapTotal),
    externalMiB: mib(m.external),
    arrayBuffersMiB: mib(m.arrayBuffers)
  };
}

// Incremental JSON reader. It parses the very large nodes object and edges array
// in bounded 16 MiB text batches, avoiding Node's ~512 MiB single-string limit.
class JsonStreamReader {
  constructor(stream) {
    this.iterator = stream[Symbol.asyncIterator]();
    this.decoder = new StringDecoder("utf8");
    this.buffer = "";
    this.index = 0;
    this.ended = false;
    this.inputBytes = 0;
  }

  async ensure() {
    while (this.index >= this.buffer.length && !this.ended) {
      const next = await this.iterator.next();
      if (next.done) {
        this.buffer = this.decoder.end();
        this.index = 0;
        this.ended = true;
      } else {
        this.inputBytes += next.value.byteLength;
        this.buffer = this.decoder.write(next.value);
        this.index = 0;
      }
    }
    return this.index < this.buffer.length;
  }

  async peek() {
    return await this.ensure() ? this.buffer[this.index] : null;
  }

  async read() {
    const ch = await this.peek();
    if (ch !== null) this.index++;
    return ch;
  }

  async skipWhitespace() {
    while (true) {
      const ch = await this.peek();
      if (ch === null || !/\s/.test(ch)) return;
      this.index++;
    }
  }

  async expect(expected) {
    const actual = await this.read();
    if (actual !== expected) {
      throw new Error("JSON stream expected " + JSON.stringify(expected) + " but received " + JSON.stringify(actual));
    }
  }

  async readStringRaw() {
    await this.skipWhitespace();
    if (await this.peek() !== '"') throw new Error("JSON stream expected a string token");
    const chars = [await this.read()];
    let escaped = false;
    while (true) {
      const ch = await this.read();
      if (ch === null) throw new Error("Unexpected EOF inside JSON string");
      chars.push(ch);
      if (escaped) escaped = false;
      else if (ch === "\\") escaped = true;
      else if (ch === '"') break;
    }
    return chars.join("");
  }

  async readValueRaw() {
    await this.skipWhitespace();
    const first = await this.peek();
    if (first === null) throw new Error("Unexpected EOF while reading JSON value");
    if (first === '"') return this.readStringRaw();

    if (first === "{" || first === "[") {
      const chars = [];
      const stack = [];
      let inString = false;
      let escaped = false;
      while (true) {
        const ch = await this.read();
        if (ch === null) throw new Error("Unexpected EOF inside JSON container");
        chars.push(ch);
        if (inString) {
          if (escaped) escaped = false;
          else if (ch === "\\") escaped = true;
          else if (ch === '"') inString = false;
          continue;
        }
        if (ch === '"') {
          inString = true;
        } else if (ch === "{") {
          stack.push("}");
        } else if (ch === "[") {
          stack.push("]");
        } else if (ch === "}" || ch === "]") {
          const expected = stack.pop();
          if (expected !== ch) throw new Error("Mismatched JSON container delimiter");
          if (stack.length === 0) break;
        }
      }
      return chars.join("");
    }

    const chars = [];
    while (true) {
      const ch = await this.peek();
      if (ch === null || ch === "," || ch === "}" || ch === "]" || /\s/.test(ch)) break;
      chars.push(await this.read());
    }
    if (!chars.length) throw new Error("Empty JSON primitive");
    return chars.join("");
  }

  async parseLargeObject(batchChars = 16 * 1024 * 1024) {
    await this.skipWhitespace();
    await this.expect("{");
    const result = Object.create(null);
    let pairs = [];
    let pendingChars = 0;
    let entries = 0;

    const flush = () => {
      if (!pairs.length) return;
      const parsed = JSON.parse("{" + pairs.join(",") + "}");
      Object.assign(result, parsed);
      entries += pairs.length;
      pairs = [];
      pendingChars = 0;
    };

    while (true) {
      await this.skipWhitespace();
      const next = await this.peek();
      if (next === "}") {
        await this.read();
        break;
      }
      const keyRaw = await this.readStringRaw();
      await this.skipWhitespace();
      await this.expect(":");
      const valueRaw = await this.readValueRaw();
      pairs.push(keyRaw + ":" + valueRaw);
      pendingChars += keyRaw.length + valueRaw.length + 1;
      if (pendingChars >= batchChars) flush();

      await this.skipWhitespace();
      const delimiter = await this.read();
      if (delimiter === "}") break;
      if (delimiter !== ",") throw new Error("Expected comma or end of JSON object");
    }
    flush();
    return { value: result, entries };
  }

  async parseLargeArray(batchChars = 16 * 1024 * 1024) {
    await this.skipWhitespace();
    await this.expect("[");
    const result = [];
    let values = [];
    let pendingChars = 0;
    let entries = 0;

    const flush = () => {
      if (!values.length) return;
      const parsed = JSON.parse("[" + values.join(",") + "]");
      for (let i = 0; i < parsed.length; i++) result.push(parsed[i]);
      entries += parsed.length;
      values = [];
      pendingChars = 0;
    };

    while (true) {
      await this.skipWhitespace();
      const next = await this.peek();
      if (next === "]") {
        await this.read();
        break;
      }
      const valueRaw = await this.readValueRaw();
      values.push(valueRaw);
      pendingChars += valueRaw.length + 1;
      if (pendingChars >= batchChars) flush();

      await this.skipWhitespace();
      const delimiter = await this.read();
      if (delimiter === "]") break;
      if (delimiter !== ",") throw new Error("Expected comma or end of JSON array");
    }
    flush();
    return { value: result, entries };
  }

  async parseRoutingGraph() {
    await this.skipWhitespace();
    await this.expect("{");
    const raw = Object.create(null);
    let nodeEntries = 0, edgeEntries = 0;

    while (true) {
      await this.skipWhitespace();
      const next = await this.peek();
      if (next === "}") {
        await this.read();
        break;
      }

      const key = JSON.parse(await this.readStringRaw());
      await this.skipWhitespace();
      await this.expect(":");
      if (key === "nodes") {
        const parsed = await this.parseLargeObject();
        raw.nodes = parsed.value;
        nodeEntries = parsed.entries;
      } else if (key === "edges") {
        const parsed = await this.parseLargeArray();
        raw.edges = parsed.value;
        edgeEntries = parsed.entries;
      } else {
        raw[key] = JSON.parse(await this.readValueRaw());
      }

      await this.skipWhitespace();
      const delimiter = await this.read();
      if (delimiter === "}") break;
      if (delimiter !== ",") throw new Error("Expected comma or end of top-level JSON object");
    }
    await this.skipWhitespace();
    if (await this.peek() !== null) throw new Error("Unexpected trailing bytes after routing JSON");
    return { raw, nodeEntries, edgeEntries, inputBytes: this.inputBytes };
  }
}

function countOwnKeys(value) {
  let count = 0;
  for (const key in value) {
    if (Object.prototype.hasOwnProperty.call(value, key)) count++;
  }
  return count;
}

async function main() {
  const report = JSON.parse(fs.readFileSync(reportPath, "utf8"));
  const compressedBytes = fs.statSync(routingPath).size;
  const inputStream = fs.createReadStream(routingPath).pipe(zlib.createGunzip());
  const reader = new JsonStreamReader(inputStream);

  const parseStart = process.hrtime.bigint();
  const parsed = await reader.parseRoutingGraph();
  const parseMs = Number((process.hrtime.bigint() - parseStart) / 1000000n);
  let raw = parsed.raw;
  global.gc();
  const parsedMemory = mem("stream-parsed real Chiba JSON after GC");

  assert.equal(raw.schemaVersion, 3, "routing input must remain schemaVersion 3");
  assert.equal(raw.region, "chiba");
  assert.equal(parsed.nodeEntries, report.nodes, "stream-parsed node count must match build report");
  assert.equal(parsed.edgeEntries, report.directedEdges, "stream-parsed edge count must match build report");
  assert.equal(countOwnKeys(raw.nodes), report.nodes);
  assert.equal(raw.edges.length, report.directedEdges);
  process.stderr.write("Parsed real Chiba JSON incrementally: " +
    parsed.nodeEntries.toLocaleString() + " nodes, " +
    parsed.edgeEntries.toLocaleString() + " directed edges; " +
    parseMs + " ms\n");

  const context = {
    window: {}, Math, Map, Set, Object, Number, String, Array, Error, URL, Promise
  };
  vm.createContext(context);
  for (const file of ["js/osm-graph.js", "js/router.js"]) {
    const source = fs.readFileSync(appDir + "/" + file, "utf8");
    vm.runInContext(source, context, { filename: file });
  }
  const O = context.window.NaviOSMGraph;
  const R = context.window.NaviRouter;
  assert(O && R, "production graph and router modules must load");

  const conversionStart = process.hrtime.bigint();
  const graph = O.toGraph(raw, { consume: true });
  const conversionMs = Number((process.hrtime.bigint() - conversionStart) / 1000000n);
  assert.equal(raw.nodes, null, "consume mode must release the source node dictionary");
  assert.equal(raw.edges, null, "consume mode must release the source edge array");
  assert.equal(graph.region, "chiba");
  assert.equal(Number(graph.metadata?.restrictionRelationsFound || 0),
    Number(report.restrictionRelationsFound || 0));
  assert.equal(Number(graph.metadata?.turnRestrictionsCompiled || graph.turnRestrictions?.length || 0),
    Number(report.turnRestrictionsCompiled || graph.turnRestrictions?.length || 0));

  raw = null;
  global.gc();
  const graphMemory = mem("converted real Chiba graph after consume-mode conversion and GC");

  const nodeCount = countOwnKeys(graph.nodes);
  let edgeCount = 0, sampleFrom = null, sampleEdge = null;
  for (const id in graph.adjacency) {
    if (!Object.prototype.hasOwnProperty.call(graph.adjacency, id)) continue;
    const list = graph.adjacency[id];
    edgeCount += list.length;
    if (sampleFrom === null && list.length) {
      sampleFrom = id;
      sampleEdge = list[0];
    }
  }
  assert.equal(nodeCount, report.nodes, "converted graph node count must match build report");
  assert.equal(edgeCount, report.directedEdges, "converted graph directed edge count must match build report");
  assert(sampleFrom !== null && sampleEdge, "converted graph must contain traversable edges");

  const route = R.findPath(graph, sampleFrom, String(sampleEdge.to), "shortest");
  assert(route && Array.isArray(route.path) && route.path.length >= 2,
    "the production router must find a path on the real Chiba graph");
  const origin = graph.nodes[sampleFrom];
  const nearby = O.nearestSegments(graph, origin.lon, origin.lat, 250, null, 8);
  assert(Array.isArray(nearby) && nearby.length > 0,
    "the production spatial index must find nearby Chiba road segments");

  // Compare the production JSON router with the NAVICSR1 route benchmark
  // using the same real station coordinates and independently snapped nodes.
  function nearestProductionNode(lon, lat) {
    const cosLat = Math.cos(lat * Math.PI / 180);
    let bestId = null, bestPoint = null, bestDistance = Infinity;
    for (const id in graph.nodes) {
      if (!Object.prototype.hasOwnProperty.call(graph.nodes, id)) continue;
      const point = graph.nodes[id];
      const dx = (point.lon - lon) * cosLat;
      const dy = point.lat - lat;
      const distance = dx * dx + dy * dy;
      if (distance < bestDistance) {
        bestDistance = distance;
        bestId = id;
        bestPoint = point;
      }
    }
    return {
      id: bestId,
      point: bestPoint,
      distanceMeters: Math.round(Math.sqrt(bestDistance) * 111320)
    };
  }
  const chibaStation = nearestProductionNode(140.1146493, 35.6126374);
  const kaihinMakuhari = nearestProductionNode(140.0422195, 35.6493429);
  assert(chibaStation.id !== null && kaihinMakuhari.id !== null,
    "production graph must snap both real station coordinates");
  const parityStart = process.hrtime.bigint();
  const productionStationRoute = R.findPath(graph, chibaStation.id, kaihinMakuhari.id, "shortest");
  const parityRouteMs = Number((process.hrtime.bigint() - parityStart) / 1000000n);
  assert(productionStationRoute && productionStationRoute.path.length > 1,
    "production JSON router must find the Chiba Station to Kaihin-Makuhari route");
  assert(Number.isFinite(productionStationRoute.km) && productionStationRoute.km > 0,
    "production JSON station route must have positive distance");

  console.log(JSON.stringify({
    pass: true,
    region: graph.region,
    schemaVersion: 3,
    routingCompressedBytes: compressedBytes,
    routingExpandedBytes: parsed.inputBytes,
    parserMs: parseMs,
    reportedNodes: report.nodes,
    convertedNodes: nodeCount,
    reportedDirectedEdges: report.directedEdges,
    convertedDirectedEdges: edgeCount,
    turnRestrictions: graph.turnRestrictions.length,
    graphConversionMs: conversionMs,
    memory: [parsedMemory, graphMemory],
    smokeRoute: { from: sampleFrom, to: String(sampleEdge.to), pathNodes: route.path.length },
    stationRouteParity: {
      startSnapMeters: chibaStation.distanceMeters,
      goalSnapMeters: kaihinMakuhari.distanceMeters,
      from: chibaStation.id,
      to: kaihinMakuhari.id,
      routeKm: Number(productionStationRoute.km.toFixed(3)),
      routeMinutes: Number(productionStationRoute.minutes.toFixed(2)),
      routeNodes: productionStationRoute.path.length,
      routerMs: parityRouteMs
    },
    spatialLookupHits: nearby.length
  }, null, 2));
}

main().catch(error => { console.error(error); process.exitCode = 1; });
