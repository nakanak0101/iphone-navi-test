// Regression test: regional load must not read raw graph metadata after raw has been released.
// Run from the app directory (the folder that contains js/): node <test-file>
const fs = require("fs"), vm = require("vm");
const elements = new Map();
function element(id) {
  const listeners = {};
  return { id, listeners, dataset: {}, textContent: "", value: "", checked: false, hidden: false, disabled: false, style: {},
    classList: { toggle() {}, add() {}, remove() {} }, setAttribute() {}, addEventListener(t, fn) { listeners[t] = fn; },
    async trigger(t = "click", e = {}) { return listeners[t]?.({ target: this, ...e }); }, showModal() {}, close() {} };
}
const document = {
  getElementById(id) { if (!elements.has(id)) elements.set(id, element(id)); return elements.get(id); },
  querySelector() { return { value: "chiba" }; }, querySelectorAll() { return []; },
  addEventListener() {}, visibilityState: "visible"
};
const store = new Map();
const localStorage = { getItem: k => store.has(k) ? store.get(k) : null, setItem: (k, v) => store.set(k, String(v)), removeItem: k => store.delete(k) };
const noop = () => {};
const stub = (overrides = {}) => new Proxy(overrides, { get: (t, k) => (k in t ? t[k] : (k === "then" ? undefined : (() => Promise.resolve(null)))) });
const nodes = { A: { lon: 139.700, lat: 35.600 }, B: { lon: 139.710, lat: 35.600 } };
const km = 0.9;
const rawGraph = { schemaVersion: 3, region: "chiba", nodes,
  edges: [{ from: "A", to: "B", km, speed: 40, way_id: "w", name: "w", highway: "residential" }, { from: "B", to: "A", km, speed: 40, way_id: "w", name: "w", highway: "residential" }],
  turnRestrictions: [{ viaNode: "B" }],
  metadata: { restrictionRelationsFound: 5, turnRestrictionsCompiled: 3, turnRestrictionsUnsupported: 1, turnRestrictionsOutsideGraph: 1 } };
const blob = o => new Blob([JSON.stringify(o)], { type: "application/json" });
const context = {
  document, localStorage, location: { protocol: "https:" }, navigator: { geolocation: { watchPosition() { return 1; }, clearWatch: noop } },
  console: { warn: noop, error: noop, log: noop }, setInterval() { return 1; }, clearInterval: noop, setTimeout, clearTimeout,
  performance: { now: () => Date.now() }, addEventListener: noop, removeEventListener: noop,
  NaviMap: stub(), NaviMapLibre: stub({ available: () => false, isReady: () => false }), NaviStorage: stub({ requestPersistence: async () => ({ persisted: false, supported: false }), persisted: async () => false }),
  NaviVoice: stub(), NaviDataManager: stub({
    download: async () => ({ files: 4, bytes: 1000 }),
    getAsset: async (r, key) => key.endsWith("routing") ? blob(rawGraph) : key.endsWith("poi") ? blob([]) : key.endsWith("addresses") ? blob([]) : null,
    inspectInstalled: async () => ({ status: "complete", region: "chiba", version: "v1", expectedFiles: 4, presentFiles: 4, missingCount: 0, manifest: {} }),
    getPMTilesSource: async () => null, storageEstimate: async () => null, formatBytes: n => n + " B", installed: async () => null }),
  Blob, Response, DecompressionStream, Math, Map, Set, Object, Number, Promise, JSON, Array, String, Error, Infinity, WeakMap, Date
};
context.window = context;
vm.createContext(context);
const files = ["js/graph.js", "js/camera.js", "js/osm-graph.js", "js/router.js", "js/navigation.js", "js/gps.js", "js/stage-diagnostics.js"];
for (const f of files) if (fs.existsSync(f)) vm.runInContext(fs.readFileSync(f, "utf8"), context, { filename: f });
vm.runInContext(fs.readFileSync("js/app.js", "utf8"), context, { filename: "js/app.js" });
(async () => {
  await elements.get("downloadRegion").trigger("click");
  await new Promise(r => setTimeout(r, 100));
  const status = elements.get("downloadStatus")?.textContent || "";
  const legend = elements.get("mapLegend")?.textContent || "";
  const fail = m => { console.error("FAIL: " + m + " | downloadStatus=" + status + " | mapLegend=" + legend); process.exit(1); };
  if (/reading 'metadata'|reading 'turnRestrictions'/.test(status)) fail("region load dereferenced the released raw graph (raw=null) after conversion");
  if (/Cannot read properties|is not a function|is not defined/.test(status)) fail("region load failed with an unexpected runtime error");
  if (!legend.includes("OSM道路データ")) fail("map legend was not updated after the graph was loaded");
  if (!legend.includes("右左折規制 3件対応")) fail("turn-restriction count from metadata is missing in the legend");
  console.log("PASS: regional load completes and reports turn-restriction metadata after releasing the raw graph");
})().catch(e => { console.error("FAIL (exception): " + e.message); process.exit(1); });
