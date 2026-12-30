"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync(process.argv[2], "utf8");

function extractFunction(name, nextName) {
  const start = source.indexOf("  function " + name);
  const end = source.indexOf("  function " + nextName, start + 1);
  assert.ok(start >= 0 && end > start, "could not extract " + name);
  return source.slice(start, end).trim();
}
const helperStart = source.indexOf("  function setGpsProbe(key, value)");
const helperEnd = source.indexOf("  function recordGpsDiagnosticError(error)", helperStart + 1);
assert.ok(helperStart >= 0 && helperEnd > helperStart, "GPS probe helper block must exist");
const recorder = source.slice(helperStart, helperEnd).trim();
const handler = extractFunction("handleGpsPosition(raw)", "startDemo");

function createHarness(accepted) {
  const probes = {};
  const mapCalls = [];
  const elements = { speed: { textContent: "" } };
  const context = {
    gpsDiagnosticState: {
      callbacks: 0, accepted: 0, rejected: 0, lastAgeMs: null, accuracyM: null,
      lastErrorCode: null, permission: "prompt", branch: "none"
    },
    recordGpsWatchSignal() {},
    recordGpsEvent() {},
    refreshGpsPermissionMismatch() {},
    publishGpsProbeState() {},
    graph: { region: null },
    safeModeGpsFollowEnabled: true,
    gpsFilter: { push(raw) { return accepted
      ? { accepted: true, position: { ...raw } }
      : { accepted: false, reason: "poor-accuracy" }; } },
    stageDiagnostics: {
      setProbe(group, key, value) { (probes[group] ||= {})[key] = value; return true; },
      refreshGpsDiagnostics() {}
    },
    NaviMapLibre: {
      isReady() { return true; },
      hasUserInteractedWithMap() { return false; },
      setGpsFollowEnabled() {},
      setGps(...args) { mapCalls.push(args); }
    },
    NaviMap: { setPosition() {} },
    NaviNavigation: { createProgressMonitor() { return {}; } },
    $: id => elements[id] || (elements[id] = { textContent: "" }),
    status() {}, activeRoute: null, activeRouteGraph: null, progressMonitor: {},
    lastRerouteAt: 0, lastAnnouncedManeuver: "", voice: false,
    NaviVoice: { speak() {} },
    Date, Math, Number, String, Object, Array, JSON
  };
  vm.createContext(context);
  vm.runInContext(recorder + "\n" + handler, context);
  return { context, probes, mapCalls };
}

const gps = { lon: 140.1, lat: 35.6, accuracy: 9, speed: 0, heading: null, timestamp: Date.now() };
{
  const h = createHarness(true);
  h.context.handleGpsPosition(gps);
  assert.equal(h.probes.gps.callbacks, 1);
  assert.equal(h.probes.gps.accepted, 1);
  assert.equal(h.probes.gps.rejected, 0);
  assert.equal(h.probes.gps.branch, "maplibre");
  assert.equal(h.mapCalls.length, 1, "Safe Mode GPS fix must use visible MapLibre");
  assert.equal(h.mapCalls[0][4].center, true, "Safe Mode GPS fix must center while follow is enabled");
  const serialized = JSON.stringify(h.probes);
  assert.equal(serialized.includes("140.1"), false);
  assert.equal(serialized.includes("35.6"), false);
}
{
  const h = createHarness(false);
  h.context.handleGpsPosition(gps);
  assert.equal(h.probes.gps.callbacks, 1);
  assert.equal(h.probes.gps.accepted, 0);
  assert.equal(h.probes.gps.rejected, 1);
  assert.equal(h.probes.gps.branch, "maplibre");
  assert.equal(h.mapCalls.length, 0, "rejected GPS fix must not be drawn");
}
console.log("PASS: production handleGpsPosition reports Safe Mode branch/counts and never places coordinates in probes");
