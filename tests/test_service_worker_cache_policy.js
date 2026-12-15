const fs = require("fs");
const vm = require("vm");
const assert = require("assert/strict");

const workerPath = process.argv[2];
if (!workerPath) throw new Error("Usage: node test_service_worker_cache_policy.js <patched-sw.js>");
const workerSource = fs.readFileSync(workerPath, "utf8");

const shell = workerSource.split("const SHELL = [", 2)[1]?.split("];", 1)[0] || "";
assert(!shell.includes('"./data/catalog.json"'), "catalog must not be pre-cached in the app shell");
assert(workerSource.includes('const CACHE = "iphone-navi-shell-v163-offline";'),
  "new app shell must receive a new cache namespace");

const handlers = Object.create(null);
const cacheKeys = [
  "iphone-navi-shell-v16-offline-old",
  "iphone-navi-shell-v162-offline-old",
  "unrelated-app-cache"
];
const deletedCaches = [];
const currentCacheEntries = [
  { url: "https://navi.test/app/data/regions/chiba/chiba.pmtiles" },
  { url: "https://navi.test/app/data/catalog.json" },
  { url: "https://navi.test/app/static.js" }
];
const deletedEntries = [];
let cacheMatchCalls = 0;
let cachePutCalls = 0;
const fetchCalls = [];
const cachedStaticResponse = { cached: true, clone() { return this; } };

const currentCache = {
  async put() { cachePutCalls++; },
  async keys() { return currentCacheEntries.slice(); },
  async delete(request) {
    deletedEntries.push(request.url);
    const index = currentCacheEntries.findIndex(item => item.url === request.url);
    if (index >= 0) currentCacheEntries.splice(index, 1);
    return index >= 0;
  }
};

const caches = {
  async match(request) {
    cacheMatchCalls++;
    return String(request.url).endsWith("/static.js") ? cachedStaticResponse : null;
  },
  async open() { return currentCache; },
  async keys() { return cacheKeys.slice(); },
  async delete(key) { deletedCaches.push(key); return true; }
};

const self = {
  location: { origin: "https://navi.test" },
  clients: { async claim() {} },
  async skipWaiting() {},
  addEventListener(type, callback) { handlers[type] = callback; }
};

function response() {
  return { ok: true, type: "basic", clone() { return this; }, marker: "network" };
}
async function dispatchFetch(url, method = "GET") {
  let responsePromise;
  const waits = [];
  const event = {
    request: { method, url, mode: "cors" },
    respondWith(promise) { responsePromise = Promise.resolve(promise); },
    waitUntil(promise) { waits.push(Promise.resolve(promise)); }
  };
  handlers.fetch(event);
  if (responsePromise) {
    const result = await responsePromise;
    await Promise.all(waits);
    return result;
  }
  await Promise.all(waits);
  return undefined;
}

const context = {
  self, caches, URL,
  fetch: async (request, options) => {
    fetchCalls.push({ request, options });
    return response();
  },
  Response: { error() { return { error: true }; } }
};
vm.createContext(context);
vm.runInContext(workerSource, context, { filename: workerPath });

(async () => {
  cacheMatchCalls = 0;
  cachePutCalls = 0;
  fetchCalls.length = 0;
  const regional = await dispatchFetch("https://navi.test/app/data/regions/chiba/chiba.pmtiles");
  assert.equal(regional.marker, "network");
  assert.equal(cacheMatchCalls, 0, "regional payload bypasses caches.match");
  assert.equal(cachePutCalls, 0, "regional payload is never copied into Cache Storage");
  assert.equal(fetchCalls.length, 1);
  assert.equal(fetchCalls[0].options.cache, "no-store");

  cacheMatchCalls = 0;
  cachePutCalls = 0;
  fetchCalls.length = 0;
  await dispatchFetch("https://navi.test/app/data/catalog.json");
  assert.equal(cacheMatchCalls, 0, "catalog bypasses caches.match");
  assert.equal(cachePutCalls, 0, "catalog is not cached");
  assert.equal(fetchCalls.length, 1);
  assert.equal(fetchCalls[0].options.cache, "no-store");

  cacheMatchCalls = 0;
  fetchCalls.length = 0;
  const staticHit = await dispatchFetch("https://navi.test/app/static.js");
  assert.equal(staticHit.cached, true);
  assert.equal(cacheMatchCalls, 1);
  assert.equal(fetchCalls.length, 0);

  cachePutCalls = 0;
  await dispatchFetch("https://navi.test/app/new-static.js");
  assert.equal(cachePutCalls, 1);

  let activation;
  handlers.activate({ waitUntil(promise) { activation = Promise.resolve(promise); } });
  await activation;
  assert(deletedCaches.includes("iphone-navi-shell-v16-offline-old"));
  assert(deletedCaches.includes("iphone-navi-shell-v162-offline-old"));
  assert(!deletedCaches.includes("unrelated-app-cache"));
  assert(deletedEntries.includes("https://navi.test/app/data/regions/chiba/chiba.pmtiles"),
    "previously cached regional package must be purged");
  assert(deletedEntries.includes("https://navi.test/app/data/catalog.json"),
    "previously cached catalog must be purged");
  assert(!deletedEntries.includes("https://navi.test/app/static.js"),
    "static app asset remains cached");

  console.log("PASS: region/catalog network-only; prior duplicates purged; static cache retained; v16/v162 cleanup scoped");
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
