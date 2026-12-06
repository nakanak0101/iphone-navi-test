const fs = require("fs");
const vm = require("vm");
const assert = require("assert/strict");

const workerPath = process.argv[2];
if (!workerPath) throw new Error("Usage: node test_service_worker_cache_policy.js <patched-sw.js>");
const workerSource = fs.readFileSync(workerPath, "utf8");

const shell = workerSource.split("const SHELL = [", 2)[1]?.split("];", 1)[0] || "";
assert(!shell.includes('"./data/catalog.json"'), "catalog must not be pre-cached in the app shell");

const handlers = Object.create(null);
const cacheKeys = ["iphone-navi-shell-v16-offline-old", "unrelated-app-cache"];
const deleted = [];
let cacheMatchCalls = 0;
let cachePutCalls = 0;
const fetchCalls = [];
const cachedStaticResponse = { cached: true, clone() { return this; } };

const caches = {
  async match(request) {
    cacheMatchCalls++;
    return String(request.url).endsWith("/static.js") ? cachedStaticResponse : null;
  },
  async open() {
    return {
      async put() { cachePutCalls++; }
    };
  },
  async keys() { return cacheKeys.slice(); },
  async delete(key) { deleted.push(key); return true; }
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
  // Regional data must go directly to the network and never touch Cache Storage.
  cacheMatchCalls = 0;
  cachePutCalls = 0;
  fetchCalls.length = 0;
  const regional = await dispatchFetch("https://navi.test/app/data/regions/chiba/chiba.pmtiles");
  assert.equal(regional.marker, "network");
  assert.equal(cacheMatchCalls, 0, "regional payload bypasses caches.match");
  assert.equal(cachePutCalls, 0, "regional payload is never copied into Cache Storage");
  assert.equal(fetchCalls.length, 1);
  assert.equal(fetchCalls[0].options.cache, "no-store");

  // Catalog is also network-only so an old Cache Storage copy cannot win over no-store.
  cacheMatchCalls = 0;
  cachePutCalls = 0;
  fetchCalls.length = 0;
  await dispatchFetch("https://navi.test/app/data/catalog.json");
  assert.equal(cacheMatchCalls, 0, "catalog bypasses caches.match");
  assert.equal(cachePutCalls, 0, "catalog is not cached");
  assert.equal(fetchCalls.length, 1);
  assert.equal(fetchCalls[0].options.cache, "no-store");

  // App shell assets remain cache-first.
  cacheMatchCalls = 0;
  fetchCalls.length = 0;
  const staticHit = await dispatchFetch("https://navi.test/app/static.js");
  assert.equal(staticHit.cached, true);
  assert.equal(cacheMatchCalls, 1);
  assert.equal(fetchCalls.length, 0);

  // A missing static asset is fetched and cached for offline app-shell use.
  cachePutCalls = 0;
  await dispatchFetch("https://navi.test/app/new-static.js");
  assert.equal(cachePutCalls, 1);

  // Activation only deletes previous caches owned by this application.
  let activation;
  handlers.activate({ waitUntil(promise) { activation = Promise.resolve(promise); } });
  await activation;
  assert(deleted.includes("iphone-navi-shell-v16-offline-old"));
  assert(!deleted.includes("unrelated-app-cache"));

  console.log("PASS: regional package/catalog network-only; app shell cache-first; cache writes limited to static assets; activation cleanup scoped");
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
