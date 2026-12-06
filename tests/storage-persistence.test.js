const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");

const appDir = process.argv[2];
if (!appDir) throw new Error("Usage: node storage-persistence.test.js <app-dir>");
const source = fs.readFileSync(appDir + "/js/storage.js", "utf8");

async function loadStorage(storageApi) {
  const context = {
    window: {},
    navigator: storageApi === undefined ? {} : { storage: storageApi },
    Promise, Object, Error
  };
  vm.createContext(context);
  vm.runInContext(source, context, { filename: "js/storage.js" });
  return context.window.NaviStorage;
}

(async () => {
  let persisted = false;
  let requestCount = 0;
  const granted = await loadStorage({
    async persist() { requestCount++; persisted = true; return true; },
    async persisted() { return persisted; }
  });
  assert.equal(await granted.persisted(), false);
  const grantResult = await granted.requestPersistence();
  assert.equal(grantResult.supported, true);
  assert.equal(grantResult.granted, true);
  assert.equal(grantResult.persisted, true);
  assert.equal(requestCount, 1, "persistence is requested once when the user initiates a download");
  assert.equal(await granted.persist(), true, "legacy persist() API remains boolean-compatible");

  const denied = await loadStorage({
    async persist() { return false; },
    async persisted() { return false; }
  });
  const deniedResult = await denied.requestPersistence();
  assert.equal(deniedResult.supported, true);
  assert.equal(deniedResult.granted, false);
  assert.equal(deniedResult.persisted, false);

  const unsupported = await loadStorage({
    async persisted() { return false; }
  });
  const unsupportedResult = await unsupported.requestPersistence();
  assert.equal(unsupportedResult.supported, false);
  assert.equal(unsupportedResult.persisted, false);

  const unavailable = await loadStorage(undefined);
  const unavailableResult = await unavailable.requestPersistence();
  assert.equal(unavailableResult.supported, false);
  assert.equal(unavailableResult.persisted, null);

  console.log("PASS: persistent storage granted/denied/unsupported states are detected without blocking data download");
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
