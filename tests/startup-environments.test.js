// Startup must not throw or leave unhandled promise rejections when browser APIs are missing. Run from app root.
const fs = require("fs"), vm = require("vm");
function run(variant) {
  const elements = new Map(), noop = () => {};
  const el = id => ({ id, listeners: {}, textContent: "", value: "", checked: false, hidden: false, disabled: false, style: {}, classList: { toggle: noop, add: noop, remove: noop },
    setAttribute: noop, addEventListener(t, fn) { this.listeners[t] = fn; }, showModal: noop, close: noop });
  const document = { getElementById(id) { if (!elements.has(id)) elements.set(id, el(id)); return elements.get(id); }, querySelector() { return { value: "chiba" }; },
    querySelectorAll() { return []; }, addEventListener: noop, visibilityState: "visible" };
  const stub = (o = {}) => new Proxy(o, { get: (t, k) => (k in t ? t[k] : (k === "then" ? undefined : (() => Promise.resolve(null))) ) });
  const navigator = {};
  if (variant !== "no-geolocation") navigator.geolocation = { watchPosition() { return 1; }, clearWatch: noop, getCurrentPosition: noop };
  if (variant === "permissions-present") navigator.permissions = { query: async () => ({ state: "prompt", addEventListener: noop, removeEventListener: noop }) };
  const store = new Map(), context = { document, navigator, localStorage: { getItem: k => store.get(k) ?? null, setItem: (k, v) => store.set(k, String(v)), removeItem: k => store.delete(k) },
    location: { protocol: "https:" }, console: { warn: noop, error: noop, log: noop }, setInterval() { return 1; }, clearInterval: noop, setTimeout, clearTimeout, performance: { now: () => Date.now() },
    addEventListener: noop, removeEventListener: noop, NaviMap: stub(), NaviMapLibre: stub({ isReady: () => false, available: () => false }), NaviStorage: stub({ requestPersistence: async () => ({ persisted: false }) }),
    NaviVoice: stub(), NaviDataManager: stub({ inspectInstalled: async () => ({ status: "missing" }), installed: async () => null }), Blob, Response, Math, Map, Set, Object, Number, Promise, JSON, Array, String, Error, Infinity, WeakMap, Date };
  context.window = context; vm.createContext(context);
  for (const f of ["js/graph.js", "js/camera.js", "js/osm-graph.js", "js/router.js", "js/navigation.js", "js/gps.js", "js/stage-diagnostics.js"]) if (fs.existsSync(f)) vm.runInContext(fs.readFileSync(f, "utf8"), context, { filename: f });
  try { vm.runInContext(fs.readFileSync("js/app.js", "utf8"), context, { filename: "js/app.js" }); }
  catch (e) { return variant + ": app.js threw during startup: " + e.message; }
  if (!elements.get("settingsBtn")?.listeners.click) return variant + ": startup did not finish wiring the UI (settingsBtn has no click handler)";
  return null;
}
(async () => {
  const rejections = []; process.on("unhandledRejection", e => rejections.push(String(e && e.message || e)));
  const problems = [];
  for (const variant of ["permissions-present", "permissions-absent", "no-geolocation"]) {
    const before = rejections.length, issue = run(variant);
    await new Promise(r => setTimeout(r, 30));
    if (issue) problems.push(issue);
    if (rejections.length > before) problems.push(variant + ": unhandled promise rejection during startup: " + rejections.slice(before).join("; "));
  }
  if (problems.length) { console.error("FAIL:\n - " + problems.join("\n - ")); process.exit(1); }
  console.log("PASS: app.js starts, wires the UI and leaves no unhandled rejections with and without the Permissions API / geolocation");
})();
