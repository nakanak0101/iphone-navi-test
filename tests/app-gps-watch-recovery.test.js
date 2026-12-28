"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync(process.argv[2], "utf8");

function block(start, end) {
  const a = source.indexOf(start);
  const b = source.indexOf(end, a + start.length);
  assert.ok(a >= 0 && b > a, "missing source range: " + start);
  return source.slice(a, b);
}
const gpsControls = block("  function updateGpsControls()", "  function handleGpsPosition(raw)");
const gpsHandler = block("  function handleGpsPosition(raw)", "  function startDemo()");
const permissionHelper = block("  async function refreshGpsPermissionDiagnostic()", "  function refreshBootProbe(startupKind)");

const nodes = new Map([
  ["stopGpsBtn", { disabled: false }],
  ["gpsWatchStatus", { textContent: "" }],
  ["locateBtn", { setAttribute(name, value) { this[name] = value; } }],
  ["speed", { textContent: "" }]
]);
const statuses = [];
let watchErrors = null;
let watchStarts = 0;
let watchStops = 0;
let filterResets = 0;
const permissionCallbacks = [];
const permission = {
  state: "granted",
  addEventListener(name, callback) {
    assert.equal(name, "change");
    permissionCallbacks.push(callback);
  }
};
const context = {
  watching: true,
  safeModeFirstGpsFixPending: true,
  gpsPermissionDenied: false,
  gpsRecovering: false,
  gpsDiagnosticState: {
    callbacks: 0, accepted: 0, rejected: 0, lastAgeMs: null,
    accuracyM: null, lastErrorCode: null, permission: "prompt", branch: "none"
  },
  graph: { region: null },
  gpsFilter: {
    reset() { filterResets++; },
    push() { return { accepted: false, reason: "poor-accuracy" }; }
  },
  progressMonitor: {},
  activeRoute: null,
  activeRouteGraph: null,
  NaviGPS: {
    start(_onUpdate, onError) { watchStarts++; watchErrors = onError; return true; },
    stop() { watchStops++; }
  },
  NaviNavigation: { createProgressMonitor() { return {}; } },
  NaviMapLibre: { isReady() { return true; }, resetUserInteraction() {} },
  NaviMap: { setPosition() {} },
  stageDiagnostics: { setProbe() {}, refreshGpsDiagnostics() {} },
  recordGpsDiagnosticError() {},
  recordGpsDiagnostic() {},
  publishGpsProbeState() {},
  refreshGpsPermissionDiagnostic() {},
  status(message) { statuses.push(message); },
  $(id) { return nodes.get(id) || { textContent: "", disabled: false, setAttribute() {} }; },
  navigator: {
    geolocation: {},
    permissions: { async query() { return permission; } }
  },
  Promise, Number, String, Math, Date, Object, Array, JSON, setTimeout, clearTimeout
};
vm.createContext(context);
vm.runInContext(gpsControls + "\n" + gpsHandler + "\n" + permissionHelper, context);

// Permission denied must clear the actual watch and reset visible state.
vm.runInContext('handleGpsWatchError({ code: 1 })', context);
assert.equal(context.watching, false);
assert.equal(context.gpsPermissionDenied, true);
assert.equal(context.gpsRecovering, false);
assert.equal(watchStops, 1);
assert.equal(nodes.get("stopGpsBtn").disabled, true);
assert.equal(nodes.get("gpsWatchStatus").textContent,
  "GPS停止中 · 位置情報が許可されていません");
assert.equal(statuses.at(-1), "位置情報が許可されていません");

// A fresh tap can start a new watch. Transient timeout does not falsely stop it.
vm.runInContext("startGpsWatch()", context);
assert.equal(context.watching, true);
assert.equal(watchStarts, 1);
watchErrors({ code: 3 });
assert.equal(context.watching, true);
assert.equal(context.gpsRecovering, true);
assert.equal(watchStops, 1);
assert.equal(nodes.get("gpsWatchStatus").textContent, "GPS再取得中");
assert.equal(statuses.at(-1), "GPS測位がタイムアウトしました。測位を再試行しています");

// The next GPS callback clears the recovering state even when the fix is filtered.
vm.runInContext('handleGpsPosition({ timestamp: Date.now(), accuracy: 40 })', context);
assert.equal(context.gpsRecovering, false);
assert.equal(nodes.get("gpsWatchStatus").textContent, "GPS測位中");

// A live permission-state transition to denied uses the same cleanup path.
context.watching = true;
context.gpsPermissionDenied = false;
vm.runInContext("refreshGpsPermissionDiagnostic()", context).then(() => {
  permission.state = "denied";
  permissionCallbacks.forEach(callback => callback());
  assert.equal(context.watching, false);
  assert.equal(context.gpsPermissionDenied, true);
  assert.equal(watchStops, 2);
  assert.equal(nodes.get("gpsWatchStatus").textContent,
    "GPS停止中 · 位置情報が許可されていません");
  console.log("PASS: GPS denied/error state reset, transient timeout retry, recovery on next callback, permission-change cleanup");
}).catch(error => {
  console.error(error);
  process.exit(1);
});
