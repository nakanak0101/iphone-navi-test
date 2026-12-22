"use strict";
const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");

const appPath = process.argv[2];
if (!appPath) throw new Error("Usage: node safe-mode-gps-marker.test.js <app.js>");
const source = fs.readFileSync(appPath, "utf8");
const start = source.indexOf("  function handleGpsPosition(raw){");
const end = source.indexOf("  function startDemo(){", start);
assert(start >= 0 && end > start, "production handleGpsPosition block must exist");
const functionSource = source.slice(start, end).trim();
assert(!/setBuildingsEnabled\(building3d\)/.test(source), "Safe Mode building flag typo remains");

function createHarness({ mapLibreReady, graphRegion = null }) {
  const calls = { mapLibre: [], canvas: [] };
  const elements = { speed: { textContent: "" }, statusLine: { textContent: "" } };
  const context = {
    gpsFilter: { push(raw) { return { accepted: true, position: { ...raw } }; } },
    graph: { region: graphRegion },
    NaviOSMGraph: { nearestSegments() { return []; } },
    stageDiagnostics: { measure(_name, fn) { return fn(); } },
    NaviMapLibre: {
      isReady() { return mapLibreReady; },
      setGps(...args) { calls.mapLibre.push(args); }
    },
    NaviMap: { setPosition(p) { calls.canvas.push(p); } },
    NaviNavigation: { createProgressMonitor() { return {}; } },
    $: id => elements[id] || (elements[id] = { textContent: "" }),
    status() {},
    activeRoute: null,
    activeRouteGraph: null,
    progressMonitor: {},
    lastRerouteAt: 0,
    lastAnnouncedManeuver: "",
    voice: false,
    NaviVoice: { speak() {} },
    Date, Math, Number, String, Object, Array, JSON
  };
  vm.createContext(context);
  vm.runInContext(functionSource, context, { filename: appPath });
  return { calls, invoke: context.handleGpsPosition };
}

const gps = { lon: 140.1, lat: 35.6, accuracy: 9, speed: 0, heading: null, timestamp: Date.now() };

// Safe Mode has no graph.region, but the visible basemap is MapLibre.
{
  const h = createHarness({ mapLibreReady: true });
  h.invoke(gps);
  assert.equal(h.calls.mapLibre.length, 1, "GPS fix must be sent to visible MapLibre renderer in Safe Mode");
  assert.deepEqual(h.calls.mapLibre[0], [140.1, 35.6, null, 0]);
  assert.equal(h.calls.canvas.length, 0, "hidden 2D canvas must not receive the only GPS update");
}

// Preserve the 2D canvas fallback when MapLibre is unavailable.
{
  const h = createHarness({ mapLibreReady: false });
  h.invoke(gps);
  assert.equal(h.calls.mapLibre.length, 0);
  assert.equal(h.calls.canvas.length, 1, "2D canvas fallback must still receive GPS fix");
  assert.equal(h.calls.canvas[0].lon, 140.1);
  assert.equal(h.calls.canvas[0].lat, 35.6);
}


 // Normal regional routing path remains routed through the existing MapLibre branch.
{
  const h = createHarness({ mapLibreReady: true, graphRegion: "chiba" });
  h.invoke(gps);
  assert.equal(h.calls.mapLibre.length, 1, "normal region mode must continue sending GPS to MapLibre");
  assert.deepEqual(h.calls.mapLibre[0], [140.1, 35.6, null, 0]);
  assert.equal(h.calls.canvas.length, 0, "normal region mode must not fall back to the hidden canvas");
}

console.log("PASS: Safe Mode and normal region GPS both target the visible MapLibre renderer; canvas fallback preserved; building flag typo absent");
