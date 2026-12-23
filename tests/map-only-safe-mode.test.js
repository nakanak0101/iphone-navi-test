#!/usr/bin/env node
"use strict";
const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");

const appPath = process.argv[2];
if (!appPath) throw new Error("Usage: node map-only-safe-mode.test.js <app.js>");
const source = fs.readFileSync(appPath, "utf8");
const start = source.indexOf("async function loadOfflineMapOnly");
assert.ok(start >= 0, "loadOfflineMapOnly must exist");

const brace = source.indexOf("{", start);
let depth = 0, end = -1, quote = null, escape = false, lineComment = false, blockComment = false;
for (let i = brace; i < source.length; i++) {
  const c = source[i], n = source[i + 1];
  if (lineComment) { if (c === "\n") lineComment = false; continue; }
  if (blockComment) { if (c === "*" && n === "/") { blockComment = false; i++; } continue; }
  if (quote) { if (escape) { escape = false; continue; } if (c === "\\") { escape = true; continue; } if (c === quote) quote = null; continue; }
  if (c === "/" && n === "/") { lineComment = true; i++; continue; }
  if (c === "/" && n === "*") { blockComment = true; i++; continue; }
  if (c === "'" || c === '"' || c === "`") { quote = c; continue; }
  if (c === "{") depth++;
  else if (c === "}" && --depth === 0) { end = i + 1; break; }
}
assert.ok(end > brace, "could not isolate loadOfflineMapOnly");
const fn = source.slice(start, end);
assert.match(fn, /NaviMapLibre\.setBuildingsEnabled\(\s*buildings3d\s*\)/,
  "Safe Mode must use the declared buildings3d setting");

function makeHarness() {
  const elements = new Map();
  const $ = id => {
    if (!elements.has(id)) elements.set(id, { hidden: false, style: {}, textContent: "" });
    return elements.get(id);
  };
  const mapLibre = {
    buildingCalls: [], initCalls: [],
    available() { return true; },
    async init(region, source) { this.initCalls.push({ region, source }); return { buildingsAvailable: true }; },
    setViewMode() {}, setFollowHeading() {},
    setBuildingsEnabled(value) { this.buildingCalls.push(value); },
    isReady() { return true; }
  };
  const context = {
    buildings3d: true, viewMode: "2d", followHeading: false, $, status() {},
    NaviDataManager: { async getPMTilesSource(region, key) { return { url: "pmtiles://synthetic", region, key }; } },
    NaviMapLibre: mapLibre, NaviMap: {}, document: { getElementById: $ }, window: {},
    console: { warn() {}, error() {}, log() {} },
    setTimeout, clearTimeout, Promise, Date, Math, Object, Array, String, Number, Boolean, Map, Error
  };
  vm.createContext(context);
  vm.runInContext(fn, context, { filename: appPath });
  return { context, elements, mapLibre };
}

(async () => {
  const h = makeHarness();
  const ok = await h.context.loadOfflineMapOnly("chiba");
  assert.equal(ok, true);
  assert.deepEqual(h.mapLibre.initCalls.map(x => x.region), ["chiba"]);
  assert.deepEqual(h.mapLibre.buildingCalls, [true]);
  assert.equal(h.elements.get("mapLibre").hidden, false);
  assert.equal(h.elements.get("mapCanvas").style.visibility, "hidden");
  assert.ok(h.elements.get("mapLegend").textContent.includes("Safe Mode"), "map-only Safe Mode legend must be updated");
  console.log("PASS: loadOfflineMapOnly initializes map-only Safe Mode without ReferenceError");
})().catch(error => { console.error(error); process.exit(1); });
