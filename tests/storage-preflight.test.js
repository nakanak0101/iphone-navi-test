const fs = require("fs");
const vm = require("vm");
const assert = require("assert/strict");

const appDir = process.argv[2];
if (!appDir) throw new Error("Usage: node storage-preflight.test.js <app-dir>");

function makeHarness(estimate) {
  let fileFetches = 0;
  const indexedDB = {
    open() {
      const request = {};
      setTimeout(() => {
        request.result = {
          objectStoreNames: { contains: () => true },
          transaction() {
            return {
              objectStore() {
                return {
                  get() {
                    const getRequest = {};
                    setTimeout(() => {
                      getRequest.result = null;
                      getRequest.onsuccess?.();
                    }, 0);
                    return getRequest;
                  }
                };
              }
            };
          }
        };
        request.onsuccess?.();
      }, 0);
      return request;
    }
  };
  const catalog = {
    regions: {
      chiba: {
        region: "chiba", status: "ready", version: "test",
        files: [{ key: "routing", name: "routing.json.gz", url: "./data/regions/chiba/routing.json.gz", bytes: 20 }]
      }
    }
  };
  const context = {
    window: {},
    indexedDB,
    location: { href: "https://navi.test/index.html", origin: "https://navi.test" },
    navigator: { storage: estimate === undefined ? undefined : { estimate: async () => estimate } },
    crypto: { subtle: {} },
    fetch: async url => {
      if (String(url).includes("catalog.json")) return { ok: true, json: async () => catalog };
      fileFetches++;
      return { ok: false, status: 503 };
    },
    Blob, File, URL, Date, Math, Number, Object, Array, Set, Promise,
    AbortController, DOMException
  };
  vm.createContext(context);
  vm.runInContext(fs.readFileSync(appDir + "/js/data-manager.js", "utf8"), context);
  return { manager: context.window.NaviDataManager, get fileFetches() { return fileFetches; } };
}

(async () => {
  const insufficient = makeHarness({ usage: 90, quota: 100 });
  const progress = [];
  let error = null;
  try { await insufficient.manager.download("chiba", p => progress.push(p)); }
  catch (e) { error = e; }
  assert(error && error.message.includes("保存容量が不足"), "known insufficient storage must stop before transfer");
  assert.equal(insufficient.fileFetches, 0, "no regional package bytes are fetched after failed preflight");
  assert(progress.some(p => p.phase === "preflight" && p.availableBytes === 10),
    "UI receives the storage estimate before transfer");

  const unknown = makeHarness(undefined);
  const unknownProgress = [];
  try { await unknown.manager.download("chiba", p => unknownProgress.push(p)); }
  catch (_) {}
  assert(unknownProgress.some(p => p.phase === "preflight-unavailable"),
    "unsupported storage estimate produces an explicit warning");
  assert.equal(unknown.fileFetches, 1, "unknown quota is a warning, not a hard block");

  console.log("PASS: storage preflight blocks known insufficient space and warns without blocking unknown quota");
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
