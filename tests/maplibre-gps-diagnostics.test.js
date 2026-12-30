"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync(process.argv[2], "utf8");

class MockMap {
  constructor() {
    this.sources = new Map();
    this.layers = new Map();
    this.handlers = {};
    this.container = { clientWidth: 240, clientHeight: 160 };
    this.debug = { projectCalls: 0, containerCalls: 0, queryCalls: 0, dimensionsPresent: false };
  }
  addControl() {}
  on(name, fn) {
    const list = this.handlers[name] || [];
    list.push(fn);
    this.handlers[name] = list;
  }
  once(name, fn) {
    if (name === "load") queueMicrotask(fn);
    else this.handlers[name] = fn;
  }
  fire(name, event) {
    const handlers = this.handlers[name];
    if (Array.isArray(handlers)) handlers.forEach(fn => fn(event));
    else if (typeof handlers === "function") handlers(event);
  }
  off(name, fn) { if (this.handlers[name] === fn) delete this.handlers[name]; }
  getStyle() { return { layers: [] }; }
  getLayer(name) { return this.layers.get(name) || null; }
  getSource(name) { return this.sources.get(name) || null; }
  addSource(name, value) { this.sources.set(name, { ...value, setData(data) { this.data = data; } }); }
  addLayer(layer) { this.layers.set(layer.id, layer); }
  hasImage() { return false; }
  addImage() {}
  getContainer() { this.debug.containerCalls++; this.debug.dimensionsPresent = Number.isFinite(this.container.clientWidth) && Number.isFinite(this.container.clientHeight); return this.container; }
  project(_coordinates) { this.debug.projectCalls++; return { x: 80, y: 60 }; }
  queryRenderedFeatures(_point, options) { this.debug.queryCalls++;
    assert.equal(Array.isArray(options.layers), true);
    assert.equal(options.layers[0], "gps-point");
    return [{ layer: { id: "gps-point" } }];
  }
  getCenter() { return { lng: 140.1, lat: 35.6 }; }
  getZoom() { return 12.34; }
  getBearing() { return 0; }
  getPitch() { return 0; }
  easeTo() {
    const fn = this.handlers.idle;
    if (fn) queueMicrotask(() => { if (this.handlers.idle === fn) delete this.handlers.idle; fn(); });
  }
  remove() {}
}
let lastMap = null;
const OriginalMockMap = MockMap;
class TrackedMockMap extends OriginalMockMap { constructor() { super(); lastMap = this; } }
const maplibregl = {
  Map: TrackedMockMap,
  NavigationControl: class {},
  addProtocol() {},
  LngLatBounds: class {}
};
class Protocol { constructor() { this.tile = () => {}; } add() {} }
class PMTiles { constructor(source) { this.source = source; } async getHeader() { return { centerLon: 140.1, centerLat: 35.6, maxZoom: 16 }; } }
const pmtiles = { Protocol, PMTiles, FileSource: class {} };
const basemaps = { layers() { return []; }, namedFlavor() { return {}; } };
const window = {
  location: { href: "https://navi.test/" },
  maplibregl, pmtiles, basemaps,
  NaviCamera: {
    pitchForMode() { return 0; },
    isReliableHeading() { return false; },
    normalizeBearing(v) { return v; },
    smoothBearing(a) { return a; }
  },
  dispatchEvent() {}
};
const canvasContext = {
  beginPath() {}, moveTo() {}, lineTo() {}, closePath() {}, fill() {}, stroke() {},
  getImageData() { return { width: 64, height: 64 }; }
};
const document = { createElement(name) {
  assert.equal(name, "canvas");
  return { width: 0, height: 0, getContext() { return canvasContext; } };
}};
const context = {
  window, maplibregl, pmtiles, basemaps, document, URL, Event, Date, Math, Number,
  Object, Array, Promise, setTimeout, clearTimeout, queueMicrotask, console
};
vm.runInNewContext(source, context, { filename: "maplibre-adapter.js" });

(async () => {
  const sourceBytes = { getBytes() { return new Uint8Array([1]); }, getKey() { return "local-test"; } };
  await window.NaviMapLibre.init("chiba", sourceBytes);
  const before = window.NaviMapLibre.getGpsDiagnostics();
  assert.equal(before.ready, true);
  assert.equal(before.gpsLayer, false);
  assert.equal(before.markerOnScreen, null);
  assert.equal(before.markerRendered, null);

  assert.equal(before.cameraFollow, "off");
  window.NaviMapLibre.setGpsFollowEnabled(true);
  assert.equal(window.NaviMapLibre.getGpsDiagnostics().cameraFollow, "following");

  window.NaviMapLibre.setGps(140.1, 35.6, null, 0);
  await new Promise(resolve => setTimeout(resolve, 5));
  const after = window.NaviMapLibre.getGpsDiagnostics();
  console.log("GPS_DIAG_TEST", JSON.stringify({ after, calls: lastMap.debug }));
  assert.equal(after.ready, true);
  assert.equal(after.gpsSource, true);
  assert.equal(after.gpsLayer, true);
  assert.equal(after.gpsDirectionLayer, true);
  assert.equal(after.markerOnScreen, true);
  assert.equal(after.markerRendered, true);
  assert.equal(after.zoom, 12.3);
  assert.equal(Number.isSafeInteger(after.lastSetGpsAgeMs), true);
  assert.equal(after.cameraFollow, "following");
  lastMap.fire("dragstart", { originalEvent: { type: "touch" } });
  assert.equal(window.NaviMapLibre.getGpsDiagnostics().cameraFollow, "paused");
  window.NaviMapLibre.resetUserInteraction();
  assert.equal(window.NaviMapLibre.getGpsDiagnostics().cameraFollow, "following");
  window.NaviMapLibre.setGpsFollowEnabled(false);
  assert.equal(window.NaviMapLibre.getGpsDiagnostics().cameraFollow, "off");
  for (const forbidden of ["lon", "lat", "longitude", "latitude"])
    assert.equal(Object.keys(after).join(",").includes(forbidden), false);
  console.log("PASS: read-only MapLibre GPS diagnostics report layer/onscreen/rendered state without coordinates");
})().catch(error => { console.error(error); process.exit(1); });
