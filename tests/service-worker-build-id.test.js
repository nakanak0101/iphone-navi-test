"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const swPath = process.argv[2];
if (!swPath) throw new Error("Usage: node service-worker-build-id.test.js <sw.js>");
const source = fs.readFileSync(swPath, "utf8");
const idMatch = source.match(/const BUILD_ID = "([0-9a-f]{12})";/);
assert.ok(idMatch, "generated 12-character BUILD_ID must be embedded in sw.js");
const buildId = idMatch[1];
const cacheMatch = source.match(/const CACHE = "([^"]+)"/);
assert.ok(cacheMatch, "cache name must be static and inspectable after generation");
assert.equal(cacheMatch[1], "iphone-navi-shell-" + buildId);

const handlers = {};
const deleted = [];
let globalMatchCalls = 0;
let cacheMatchCalls = 0;
let cachePutCalls = 0;
const currentCache = {
  async match() { cacheMatchCalls++; return null; },
  async put() { cachePutCalls++; },
  async keys() { return []; },
  async delete() { return true; }
};
const caches = {
  async keys() { return ["iphone-navi-shell-v164-offline", "iphone-navi-shell-oldbuild", "unrelated-cache"]; },
  async delete(key) { deleted.push(key); return true; },
  async open(key) { assert.equal(key, cacheMatch[1]); return currentCache; },
  async match() { globalMatchCalls++; throw new Error("global caches.match must never be used"); }
};
const self = {
  location: { origin: "https://navi.test" },
  clients: { async claim() {} },
  addEventListener(name, callback) { handlers[name] = callback; },
  async skipWaiting() {}
};
const fetched = [];
const context = {
  self, caches, URL, Promise, Error, console,
  Response: { error() { return { error: true }; } },
  fetch: async (request, options) => {
    fetched.push({ request, options });
    return { ok: true, type: "basic", clone() { return {}; } };
  }
};
vm.runInNewContext(source, context, { filename: swPath });

(async () => {
  let activationPromise;
  handlers.activate({ waitUntil(promise) { activationPromise = promise; } });
  await activationPromise;
  assert.deepEqual(deleted, ["iphone-navi-shell-v164-offline", "iphone-navi-shell-oldbuild"]);

  let buildInfoResponse;
  const buildInfoRequest = { method: "GET", url: "https://navi.test/data/build-info.json", mode: "cors" };
  handlers.fetch({
    request: buildInfoRequest,
    respondWith(promise) { buildInfoResponse = promise; },
    waitUntil() {}
  });
  await buildInfoResponse;
  assert.deepEqual(fetched.at(-1).options, { cache: "no-store" });

  let appResponse;
  const appRequest = { method: "GET", url: "https://navi.test/js/app.js", mode: "cors" };
  handlers.fetch({
    request: appRequest,
    respondWith(promise) { appResponse = promise; },
    waitUntil(promise) { this.waiting = promise; }
  });
  await appResponse;
  assert.ok(cacheMatchCalls >= 1, "JS must be checked in the current cache");
  assert.equal(globalMatchCalls, 0, "old global cache search must be eliminated");
  assert.ok(cachePutCalls >= 1, "successful network response should be cached in current cache");

  let reply = null;
  handlers.message({ data: { type: "get-build" }, ports: [{ postMessage(value) { reply = value; } }] });
  assert.equal(reply.type, "build-info");
  assert.equal(reply.buildId, buildId);
  assert.equal(reply.cache, cacheMatch[1]);
  console.log("PASS: current-cache fetch, old shell cleanup, no-store build-info and get-build message");
})().catch(error => { console.error(error); process.exit(1); });
