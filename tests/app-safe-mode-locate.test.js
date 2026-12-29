"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync(process.argv[2], "utf8");

function extractBetween(startMarker, endMarker) {
  const start = source.indexOf(startMarker);
  const end = source.indexOf(endMarker, start + startMarker.length);
  assert.ok(start >= 0 && end > start, "source boundary missing: " + startMarker);
  return source.slice(start, end).trim();
}
const handler = extractBetween("  function handleGpsPosition(raw){", "  function startDemo(){");
const gpsHelpers = extractBetween("  function setGpsState(nextState)", "  function handleGpsPosition(raw){");

function makeGpsHarness({ graphRegion = null, userInteracted = false } = {}) {
  const calls = [];
  const statuses = [];
  const elements = {
    speed: { textContent: "" },
    stopGpsBtn: { disabled: false },
    gpsWatchStatus: { textContent: "" },
    locateBtn: { setAttribute(name, value) { this[name] = value; } }
  };
  const context = {
    watching: false,
    safeModeFirstGpsFixPending: true,
    gpsPermissionDenied: false,
    gpsState: "idle",
    gpsLastActivityAt: 0,
    gpsDiagnosticState: { state: "idle" },
    publishGpsProbeState() {},
    document: { visibilityState: "visible", addEventListener() {} },
    setInterval() { return 1; },
    clearInterval() {},
    gpsFilter: {
      reset() {},
      push(raw) { return { accepted: true, position: { ...raw } }; }
    },
    graph: { region: graphRegion },
    activeRoute: null, activeRouteGraph: null, progressMonitor: {},
    voice: false,
    stageDiagnostics: { measure(_name, fn) { return fn(); }, refreshGpsDiagnostics() {} },
    NaviOSMGraph: { nearestSegments() { return []; } },
    NaviMapLibre: {
      isReady() { return true; },
      hasUserInteractedWithMap() { return userInteracted; },
      setGps(...args) { calls.push(args); },
      centerOnGps() { return true; },
      resetUserInteraction() {}
    },
    NaviMap: { setPosition() {} },
    NaviNavigation: { createProgressMonitor() { return {}; } },
    NaviVoice: { speak() {} },
    NaviGPS: { start() { return true; }, stop() {} },
    recordGpsDiagnostic() {},
    recordGpsDiagnosticError() {},
    refreshGpsPermissionDiagnostic() {},
    updateGpsControls() {},
    $: id => elements[id] || (elements[id] = { textContent: "" }),
    status(message) { statuses.push(message); },
    Date, Math, Number, String, Object, Array, JSON
  };
  vm.createContext(context);
  vm.runInContext(gpsHelpers + "\n" + handler, context);
  return { context, calls, statuses };
}

const sample = { lon: 140.1, lat: 35.6, accuracy: 9, speed: 0, heading: null, timestamp: Date.now() };

// Safe Mode first accepted fix centers once; later fixes update marker only.
{
  const h = makeGpsHarness();
  h.context.handleGpsPosition(sample);
  assert.equal(h.calls.length, 1);
  assert.equal(h.calls[0].length, 5);
  assert.equal(h.calls[0][4].center, true);
  assert.equal(h.context.safeModeFirstGpsFixPending, false);
  h.context.handleGpsPosition({ ...sample, timestamp: Date.now() + 1 });
  assert.equal(h.calls.length, 2);
  assert.equal(h.calls[1][4].center, false);
}

// A user gesture before the first fix suppresses automatic recentering.
{
  const h = makeGpsHarness({ userInteracted: true });
  h.context.handleGpsPosition(sample);
  assert.equal(h.calls[0][4].center, false);
}

// Normal regional mode keeps the old four-argument API/default center behavior.
{
  const h = makeGpsHarness({ graphRegion: "chiba" });
  h.context.handleGpsPosition(sample);
  assert.equal(h.calls.length, 1);
  assert.equal(h.calls[0].length, 4);
}

console.log("PASS: Safe Mode first fix centers once, manual interaction suppresses it, normal region branch keeps legacy four-argument call");
