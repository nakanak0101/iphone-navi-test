"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync(process.argv[2], "utf8");

let lastMap = null;
class MockMap {
  constructor() {
    lastMap = this;
    this.sources = new Map();
    this.layers = new Map();
    this.handlers = new Map();
    this.easeCalls = [];
    this.zoom = 12;
    this.container = { clientWidth: 240, clientHeight: 160 };
  }
  addControl() {}
  on(name, fn) {
    const list = this.handlers.get(name) || [];
    list.push(fn);
    this.handlers.set(name, list);
  }
  once(name, fn) {
    if (name === "load") queueMicrotask(fn);
    else {
      const list = this.handlers.get(name) || [];
      list.push(fn);
      this.handlers.set(name, list);
    }
  }
  off(name, fn) {
    this.handlers.set(name, (this.handlers.get(name) || []).filter(item => item !== fn));
  }
  fire(name, event) {
    for (const fn of [...(this.handlers.get(name) || [])]) fn(event);
  }
  getStyle() { return { layers: [] }; }
  getLayer(name) { return this.layers.get(name) || null; }
  getSource(name) { return this.sources.get(name) || null; }
  addSource(name, value) {
    this.sources.set(name, { ...value, setData(data) { this.data = data; } });
  }
  addLayer(layer) { this.layers.set(layer.id, layer); }
  hasImage() { return false; }
  addImage() {}
  getContainer() { return this.container; }
  project() { return { x: 80, y: 60 }; }
  queryRenderedFeatures() { return [{ layer: { id: "gps-point" } }]; }
  getCenter() { return { lng: 140.1, lat: 35.6 }; }
  getZoom() { return this.zoom; }
  getBearing() { return 0; }
  getPitch() { return 0; }
  easeTo(options) {
    this.easeCalls.push({ ...options });
    if (Number.isFinite(options.zoom)) this.zoom = options.zoom;
    const listeners = [...(this.handlers.get("idle") || [])];
    this.handlers.delete("idle");
    queueMicrotask(() => listeners.forEach(fn => fn()));
  }
  remove() {}
}
const maplibregl = {
  Map: MockMap,
  NavigationControl: class {},
  addProtocol() {},
  LngLatBounds: class {}
};
class Protocol { constructor() { this.tile = () => {}; } add() {} }
class PMTiles {
  constructor(source) { this.source = source; }
  async getHeader() { return { centerLon: 140.1, centerLat: 35.6, maxZoom: 16 }; }
}
const pmtiles = { Protocol, PMTiles, FileSource: class {} };
const basemaps = { layers() { return []; }, namedFlavor() { return {}; } };
const window = {
  location: { href: "https://navi.test/" }, maplibregl, pmtiles, basemaps,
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
  const bytes = { getBytes() { return new Uint8Array([1]); }, getKey() { return "local-test"; } };
  await window.NaviMapLibre.init("chiba", bytes);
  const adapter = window.NaviMapLibre;

  // Existing four-argument calls retain center=true.
  let before = lastMap.easeCalls.length;
  adapter.setGps(140.1, 35.6, null, 0);
  assert.equal(lastMap.easeCalls.length, before + 1);
  assert.ok(Array.isArray(lastMap.easeCalls.at(-1).center));

  // Safe Mode can update the marker without moving the camera.
  before = lastMap.easeCalls.length;
  adapter.setGps(140.11, 35.61, null, 0, { center: false });
  assert.equal(lastMap.easeCalls.length, before);
  assert.equal(adapter.hasUserInteractedWithMap(), false);

  // Explicit locate centers on the last point and raises zoom to at least 14.
  assert.equal(adapter.centerOnGps(), true);
  assert.equal(lastMap.easeCalls.at(-1).zoom, 14);
  assert.ok(Array.isArray(lastMap.easeCalls.at(-1).center));
  lastMap.zoom = 16;
  assert.equal(adapter.centerOnGps(), true);
  assert.equal(lastMap.easeCalls.at(-1).zoom, 16);

  // Only user-originated gestures disable automatic first-fix following.
  adapter.resetUserInteraction();
  lastMap.fire("zoomstart", {});
  assert.equal(adapter.hasUserInteractedWithMap(), false);
  lastMap.fire("dragstart", { originalEvent: { type: "touch" } });
  assert.equal(adapter.hasUserInteractedWithMap(), true);
  adapter.resetUserInteraction();
  assert.equal(adapter.hasUserInteractedWithMap(), false);

  // Zoom/pinch gesture is also recognized without exposing any coordinates.
  lastMap.fire("zoomstart", { originalEvent: { type: "touch" } });
  assert.equal(adapter.hasUserInteractedWithMap(), true);

  console.log("PASS: setGps defaults to centering, center:false updates marker only, locate zooms to max(current,14), user gestures are tracked");
})().catch(error => { console.error(error); process.exit(1); });
