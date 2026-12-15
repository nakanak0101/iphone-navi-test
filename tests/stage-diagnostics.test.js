"use strict";
const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const sourcePath = process.argv[2];
if (!sourcePath) throw new Error("Usage: node stage-diagnostics.test.js <stage-diagnostics.js>");

let clock = 0;
const listeners = {};
const elements = new Map();
function element(id) {
  if (!elements.has(id)) elements.set(id, {
    id, open: false, hidden: false, textContent: "",
    addEventListener(type, callback) { listeners[id + ":" + type] = callback; }
  });
  return elements.get(id);
}
const document = { getElementById: element };
const window = {
  performance: { now() { clock += 2; return clock; }, memory: { usedJSHeapSize: 12345678 } },
  NaviOSMGraph: {
    toGraph(value) { return { source: value }; },
    searchName(_records, _query, _limit) { return ["result"]; }
  },
  NaviRouter: { findPath(_graph, _start, _goal) { return { path: ["A", "B"] }; } }
};
const context = { window, document, performance: window.performance, fetch: async () => ({ ok: true, json: async () => ({ sourceCommit: "abc123", workflowRunId: "77", runAttempt: "1" }) }),
  Object, Array, Number, String, Math, Reflect, Promise, Error, console };
vm.createContext(context);
vm.runInContext(fs.readFileSync(sourcePath, "utf8"), context, { filename: sourcePath });

async function main() {
  const raw = { safe: true };
  assert.equal(window.NaviOSMGraph.toGraph(raw).source, raw);
  assert.deepEqual(Array.from(window.NaviOSMGraph.searchName([], "PRIVATE_SEARCH_TERM")), ["result"]);
  window.NaviOSMGraph.searchName([], "ANOTHER_PRIVATE_TERM");
  assert.equal(window.NaviRouter.findPath({}, "PRIVATE_START", "PRIVATE_GOAL").path.length, 2);
  assert.equal(window.NaviDiagnostics.measure("routing.json_parse", () => 42, { assetBlobBytes: 123 }), 42);
  assert.equal(await window.NaviDiagnostics.measureAsync("routing.decompress_text", async () => "decoded", { assetBlobBytes: 456 }), "decoded");
  const stats = window.NaviDiagnostics.snapshot();
  assert.equal(stats["routing.graph_convert"].count, 1);
  assert.equal(stats["search.first_call_index_plus_query"].count, 1);
  assert.equal(stats["search.cached_query"].count, 1);
  assert.equal(stats["routing.find_path"].count, 1);
  assert.equal(stats["routing.json_parse"].assetBlobBytes, 123);
  assert.equal(stats["routing.decompress_text"].assetBlobBytes, 456);
  const serialized = JSON.stringify(stats);
  assert(!serialized.includes("PRIVATE_SEARCH_TERM"));
  assert(!serialized.includes("PRIVATE_START"));
  assert(!serialized.includes("PRIVATE_GOAL"));
  element("diagnosticsPanel").open = true;
  await window.NaviDiagnostics.refresh();
  assert.match(element("diagnosticsBuild").textContent, /abc123.*77/);
  assert.match(element("diagnosticsHeap").textContent, /JavaScript heap only|JavaScript heapのみ/);
  console.log("PASS: diagnostics wraps graph/search/router calls, records durations only, and exposes build/heap metadata");
}
main().catch(error => { console.error(error); process.exitCode = 1; });
