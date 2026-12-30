"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync(process.argv[2], "utf8");

const panel = { open: true, addEventListener() {} };
const output = { textContent: "" };
const copyButton = { textContent: "", addEventListener(name, fn) { if (name === "click") this.click = fn; } };
const nodes = new Map([
  ["diagnosticsPanel", panel],
  ["gpsDiagnosticsOutput", output],
  ["diagnosticsOutput", { textContent: "" }],
  ["diagnosticsHeap", { textContent: "" }],
  ["diagnosticsBuild", { textContent: "" }],
  ["refreshDiagnostics", { addEventListener() {} }],
  ["copyGpsDiagnostics", copyButton],
  ["mapLibre", { hidden: false, style: {} }],
  ["mapCanvas", { hidden: true, style: {} }]
]);
const windowListeners = {};
const window = {
  performance: { now: () => 1 },
  NaviOSMGraph: null,
  NaviRouter: null,
  addEventListener(name, fn) { windowListeners[name] = fn; },
  dispatchEvent() {},
  NAVI_BUILD_ID: "fd391ef48934"
};
const copied = [];
const navigator = {
  geolocation: {},
  permissions: null,
  serviceWorker: null,
  clipboard: { async writeText(text) { copied.push(text); } }
};
const context = {
  window, navigator,
  document: { getElementById(id) { return nodes.get(id) || null; } },
  fetch: async () => ({ ok: false }),
  performance: window.performance,
  setTimeout, clearTimeout, Promise, Date, Math, Number, String, Object, Array, JSON, Reflect,
  console
};
vm.runInNewContext(source, context, { filename: "stage-diagnostics.js" });
const api = window.NaviDiagnostics;
assert.ok(api && typeof api.setProbe === "function" && typeof api.probeSnapshot === "function");

assert.equal(api.setProbe("gps", "callbacks", 1), true);
assert.equal(api.setProbe("gps", "accuracyM", 9), true);
assert.equal(api.setProbe("gps", "accepted", 1), true);
assert.equal(api.setProbe("gps", "branch", "maplibre"), true);
assert.equal(api.setProbe("map", "ready", true), true);
assert.equal(api.setProbe("map", "gpsLayer", false), true);
assert.equal(api.setProbe("map", "markerRendered", false), true);
assert.equal(api.setProbe("map", "cameraFollow", "following"), true);
assert.equal(api.setProbe("map", "cameraFollow", "paused"), true);
assert.equal(api.setProbe("map", "cameraFollow", "off"), true);
assert.equal(api.setProbe("map", "cameraFollow", "center=140.1,35.6"), false);
assert.equal(api.setProbe("build", "runtimeBuildId", "fd391ef48934"), true);
assert.equal(api.setProbe("boot", "lastPhase", "decompress"), true);
assert.equal(api.setProbe("boot", "startupKind", "safe"), true);

// Coordinate-like decimals and arbitrary strings must be rejected by schema type/range.
assert.equal(api.setProbe("gps", "accuracyM", 140.1), false);
assert.equal(api.setProbe("gps", "lastAgeMs", 35.6), false);
assert.equal(api.setProbe("map", "zoom", 35.6), false);
assert.equal(api.setProbe("gps", "branch", "lat=35.6"), false);
assert.equal(api.setProbe("boot", "lastPhase", "GPS at 140.1,35.6"), false);
assert.equal(api.setProbe("build", "runtimeBuildId", "140.1"), false);
assert.equal(api.setProbe("gps", "longitude", 140.1), false);

const snap = api.probeSnapshot();
assert.equal(snap.gps.callbacks, 1);
assert.equal(snap.map.gpsLayer, false);
assert.equal(output.textContent.includes("GPS取得: OK"), true);
assert.equal(output.textContent.includes("reason=layer-missing"), true);
assert.equal(output.textContent.includes("cameraFollow=off"), true);

(async () => {
  assert.equal(await api.copyProbes(), true);
  const text = copied[0];
  assert.ok(text.includes("GPS取得: OK"));
  assert.ok(text.includes("reason=layer-missing"));
  for (const forbidden of ["140.1", "35.6", "longitude", "latitude", "目的地", "検索語"])
    assert.equal(text.includes(forbidden), false, "diagnostic output must not contain " + forbidden);
  assert.equal(JSON.stringify(snap).includes("lon"), false);
  assert.equal(JSON.stringify(snap).includes("lat"), false);
  console.log("PASS: GPS probe allow-list rejects coordinate-like values and free strings; copied diagnostics contain no location data");
})().catch(error => { console.error(error); process.exit(1); });
