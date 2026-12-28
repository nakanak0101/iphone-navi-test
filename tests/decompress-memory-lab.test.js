"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const zlib = require("node:zlib");

const htmlPath = process.argv[2];
if (!htmlPath) throw new Error("Usage: node decompress-memory-lab.test.js <decompress-memory-lab.html>");
const html = fs.readFileSync(htmlPath, "utf8");
const match = html.match(/<script>([\s\S]*?)<\/script>/);
assert.ok(match, "standalone memory lab script must exist");
const source = match[1];
assert.ok(source.includes('const DATA_URL = "./data/regions/chiba/chiba-routing.json.gz"'));
assert.ok(source.includes('cache: "no-store"'));
assert.ok(source.includes('展開済み '));
assert.ok(!source.includes("bytes / total"), "expanded bytes must not be divided by compressed Content-Length");
assert.ok(source.includes("JSON.parse(textResult.text)"));
assert.ok(!/localStorage|indexedDB|putAsset|deleteKeys/.test(source),
  "memory lab must not read or mutate persistent app storage");

const eventNodes = new Map();
const document = {
  getElementById(id) {
    if (!eventNodes.has(id)) {
      eventNodes.set(id, {
        disabled: false,
        textContent: "",
        style: {},
        addEventListener() {}
      });
    }
    return eventNodes.get(id);
  }
};
const window = {};
const context = {
  window, document,
  navigator: { clipboard: { async writeText() {} } },
  performance,
  Response, TransformStream, DecompressionStream, TextDecoder, Blob,
  Uint8Array, ArrayBuffer, Number, Object, Array, Set, Math, Date, JSON,
  Promise, setTimeout, clearTimeout, console,
  confirm: () => true
};
vm.createContext(context);
vm.runInContext(source, context, { filename: "decompress-memory-lab.html" });
const api = context.window.NaviDecompressMemoryLab;
assert.ok(api && typeof api.executeMode === "function");

(async () => {
  const sample = JSON.stringify({
    schemaVersion: 3,
    nodes: { "n1": { lon: 140.1, lat: 35.6 }, "n2": { lon: 140.2, lat: 35.7 } },
    edges: [{ from: "n1", to: "n2" }, { from: "n2", to: "n1" }]
  });
  const compressed = zlib.gzipSync(Buffer.from(sample, "utf8"));
  const expectedExpanded = Buffer.byteLength(sample, "utf8");
  const requests = [];
  const fetcher = async (url, options) => {
    requests.push({ url, cache: options && options.cache });
    return new Response(compressed, {
      status: 200,
      headers: { "content-length": String(compressed.length) }
    });
  };

  const e1 = await api.executeMode("E1", fetcher);
  assert.equal(e1.expandedBytes, expectedExpanded);
  assert.equal(e1.textChars, null);
  assert.equal(e1.nodeCount, null);

  const e2 = await api.executeMode("E2", fetcher);
  assert.equal(e2.expandedBytes, expectedExpanded);
  assert.equal(e2.textChars, sample.length);

  const e3 = await api.executeMode("E3", fetcher);
  assert.equal(e3.expandedBytes, expectedExpanded);
  assert.equal(e3.textChars, sample.length);

  const e4 = await api.executeMode("E4", fetcher);
  assert.equal(e4.expandedBytes, expectedExpanded);
  assert.equal(e4.blobBytes, expectedExpanded);

  const e5 = await api.executeMode("E5", fetcher);
  assert.equal(e5.expandedBytes, expectedExpanded);
  assert.equal(e5.nodeCount, 2);
  assert.equal(e5.edgeCount, 2);
  assert.ok(Number.isFinite(e5.parseMs));

  assert.equal(requests.length, 5);
  assert.ok(requests.every(item => item.url === "./data/regions/chiba/chiba-routing.json.gz"));
  assert.ok(requests.every(item => item.cache === "no-store"));

  for (const result of [e1, e2, e3, e4, e5]) {
    for (const key of Object.keys(result)) {
      if (key === "mode") continue;
      assert.equal(typeof result[key] === "string", false,
        "results must be numeric/null only; got string field " + key);
    }
  }
  console.log("PASS: E1 discard, E2 native text, E3 streaming TextDecoder, E4 Blob parts and E5 JSON.parse produce matching byte counts on synthetic gzip; no storage writes or content output");
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
