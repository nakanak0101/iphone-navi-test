export async function runStorageFaultInjection() {
  const manager = window.NaviDataManager;
  const assert = (condition, message) => {
    if (!condition) throw new Error(message);
  };
  assert(manager && typeof manager.download === "function",
    "The packaged app's NaviDataManager is not loaded");

  const scenarioNames = [];
  const originalFetch = window.fetch;
  const originalPut = IDBObjectStore.prototype.put;
  const storageDescriptor = Object.getOwnPropertyDescriptor(navigator, "storage");
  let activePackage = null;
  let quota = { usage: 0, quota: 1024 * 1024 };
  let fileFetchCount = 0;
  let interruptPoiOnce = false;
  let stage = "setup";

  function installStorageEstimate() {
    Object.defineProperty(navigator, "storage", {
      configurable: true,
      value: { estimate: async () => ({ ...quota }) }
    });
  }

  function makePackage(version) {
    return {
      region: "chiba",
      status: "ready",
      version,
      files: [
        { key: "routing", name: "routing.bin", url: "./fault-fixtures/routing.bin", bytes: 4,
          type: "application/octet-stream" },
        { key: "poi", name: "poi.bin", url: "./fault-fixtures/poi.bin", bytes: 4,
          type: "application/octet-stream" }
      ]
    };
  }

  function installFetch(packageInfo) {
    activePackage = packageInfo;
    window.fetch = async (input, options) => {
      const url = new URL(typeof input === "string" ? input : input.url, location.href);
      if (url.pathname.endsWith("/data/catalog.json")) {
        return new Response(JSON.stringify({ regions: { chiba: activePackage } }), {
          status: 200, headers: { "Content-Type": "application/json" }
        });
      }
      if (url.pathname.includes("/fault-fixtures/")) {
        fileFetchCount++;
        if (url.pathname.endsWith("/poi.bin") && interruptPoiOnce) {
          interruptPoiOnce = false;
          const body = new ReadableStream({
            start(controller) {
              controller.enqueue(new Uint8Array([9, 8]));
              controller.error(new TypeError("Injected mid-stream network interruption"));
            }
          });
          return new Response(body, { status: 200, headers: {
            "Content-Type": "application/octet-stream"
          }});
        }
        const bytes = url.pathname.endsWith("/routing.bin")
          ? new Uint8Array([1, 2, 3, 4])
          : new Uint8Array([5, 6, 7, 8]);
        return new Response(bytes, { status: 200, headers: {
          "Content-Type": "application/octet-stream"
        }});
      }
      return originalFetch(input, options);
    };
  }

  async function openDb() {
    return new Promise((resolve, reject) => {
      const request = indexedDB.open("iphone-navi", 2);
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
  }

  async function readKeys() {
    const db = await openDb();
    try {
      return await new Promise((resolve, reject) => {
        const tx = db.transaction("assets", "readonly");
        const request = tx.objectStore("assets").getAllKeys();
        request.onsuccess = () => resolve(request.result.map(String));
        request.onerror = () => reject(request.error);
      });
    } finally {
      db.close();
    }
  }

  async function writeStore(write) {
    const db = await openDb();
    try {
      await new Promise((resolve, reject) => {
        const tx = db.transaction("assets", "readwrite");
        tx.oncomplete = resolve;
        tx.onerror = () => reject(tx.error);
        tx.onabort = () => reject(tx.error || new Error("Injected test transaction aborted"));
        write(tx.objectStore("assets"));
      });
    } finally {
      db.close();
    }
  }

  async function clearFixtureState() {
    try { await manager.remove("chiba"); } catch (_) {}
    const keys = await readKeys();
    const fixtureKeys = keys.filter(key =>
      key.includes(":fi-") || key.includes(":old-fi-"));
    if (fixtureKeys.length) {
      await writeStore(store => fixtureKeys.forEach(key => store.delete(key)));
    }
  }

  async function seedPreviousManifest(label) {
    await clearFixtureState();
    const key = "region:chiba:old-fi-" + label + ":asset";
    const blob = new Blob(["old-generation"], { type: "text/plain" });
    await writeStore(store => {
      store.put(blob, key);
      store.put({ name: "old.bin", type: "text/plain", region: "chiba",
        version: "old-fi-" + label }, key + ":meta");
      store.put({
        region: "chiba",
        version: "old-fi-" + label,
        installedAt: 1,
        files: [key],
        assets: { routing: key }
      }, "region:chiba:manifest");
    });
    return { key, version: "old-fi-" + label };
  }

  async function assertPreviousManifest(previous, label) {
    const manifest = await manager.installed("chiba");
    assert(manifest && manifest.version === previous.version,
      label + ": previous manifest was replaced after a failed download");
    const blob = await manager.getAsset("chiba", "routing");
    assert(blob && await blob.text() === "old-generation",
      label + ": previous generation's asset is no longer readable");
  }

  async function assertNoNewFixtureAssets(version, label) {
    const keys = await readKeys();
    assert(!keys.some(key => key.startsWith("region:chiba:" + version + ":")),
      label + ": incomplete new-generation assets were not cleaned");
  }

  try {
    installStorageEstimate();

    // 1. A known insufficient quota must stop before any regional file transfer.
    stage = "quota-preflight";
    const previousQuota = await seedPreviousManifest("quota");
    const quotaVersion = "fi-quota";
    installFetch(makePackage(quotaVersion));
    quota = { usage: 90, quota: 97 };
    fileFetchCount = 0;
    let quotaError = null;
    try { await manager.download("chiba"); } catch (error) { quotaError = error; }
    assert(quotaError && String(quotaError.message).includes("保存容量が不足"),
      "Known insufficient storage did not reject the download");
    assert(fileFetchCount === 0, "Quota preflight fetched regional bytes before rejecting");
    await assertPreviousManifest(previousQuota, "quota preflight");
    scenarioNames.push("known-quota-insufficient:PASS");

    // 2. A quota-like write failure on the second file must roll back the partial generation.
    stage = "asset-write-failure";
    const previousAsset = await seedPreviousManifest("asset-write");
    const assetVersion = "fi-asset-write";
    installFetch(makePackage(assetVersion));
    quota = { usage: 0, quota: 1024 * 1024 };
    IDBObjectStore.prototype.put = function(value, key) {
      if (typeof key === "string" &&
          key.startsWith("region:chiba:" + assetVersion + ":") &&
          key.endsWith(":poi")) {
        throw new DOMException("Injected quota-like write failure", "QuotaExceededError");
      }
      return originalPut.call(this, value, key);
    };
    let assetError = null;
    try { await manager.download("chiba"); } catch (error) { assetError = error; }
    IDBObjectStore.prototype.put = originalPut;
    assert(assetError && (assetError.name === "QuotaExceededError" ||
      String(assetError).includes("QuotaExceededError")),
      "Injected regional asset write failure was not surfaced");
    await assertPreviousManifest(previousAsset, "asset write failure");
    await assertNoNewFixtureAssets(assetVersion, "asset write failure");
    scenarioNames.push("asset-write-quota-failure:PASS");

    // 3. A failed atomic manifest commit must leave the prior manifest and assets intact.
    stage = "manifest-commit-failure";
    const previousManifest = await seedPreviousManifest("manifest-commit");
    const manifestVersion = "fi-manifest-commit";
    installFetch(makePackage(manifestVersion));
    IDBObjectStore.prototype.put = function(value, key) {
      if (key === "region:chiba:manifest" && value?.version === manifestVersion) {
        throw new DOMException("Injected manifest commit failure", "QuotaExceededError");
      }
      return originalPut.call(this, value, key);
    };
    let manifestError = null;
    try { await manager.download("chiba"); } catch (error) { manifestError = error; }
    IDBObjectStore.prototype.put = originalPut;
    assert(manifestError && (manifestError.name === "QuotaExceededError" ||
      String(manifestError).includes("QuotaExceededError")),
      "Injected manifest commit failure was not surfaced");
    await assertPreviousManifest(previousManifest, "manifest commit failure");
    await assertNoNewFixtureAssets(manifestVersion, "manifest commit failure");
    scenarioNames.push("manifest-commit-failure:PASS");

    // 4. A mid-stream interruption cleans the partial generation; a fresh retry commits cleanly.
    const previousRetry = await seedPreviousManifest("retry");
    const retryVersion = "fi-retry";
    installFetch(makePackage(retryVersion));
    interruptPoiOnce = true;
    let interruptedError = null;
    try { await manager.download("chiba"); } catch (error) { interruptedError = error; }
    assert(interruptedError, "Injected mid-stream interruption unexpectedly succeeded");
    await assertPreviousManifest(previousRetry, "interrupted download");
    await assertNoNewFixtureAssets(retryVersion, "interrupted download");

    // Retry starts at the first file; this is a clean restart, not byte-range resume.
    stage = "retry-after-interruption";
    const retryResult = await manager.download("chiba");
    assert(retryResult && retryResult.files === 2, "Retry did not install both package files");
    const installed = await manager.installed("chiba");
    assert(installed && installed.version === retryVersion && installed.files.length === 2,
      "Retry did not atomically install the new manifest");
    const routing = await manager.getAsset("chiba", "routing");
    const poi = await manager.getAsset("chiba", "poi");
    assert(routing && routing.size === 4 && poi && poi.size === 4,
      "Retry-installed assets are not readable from the new manifest");
    const keysAfterSuccess = await readKeys();
    assert(!keysAfterSuccess.includes(previousRetry.key),
      "Previous generation asset was not removed after successful commit");
    scenarioNames.push("stream-interruption-cleanup-and-retry:PASS");

    stage = "success-cleanup";
    await manager.remove("chiba");
    return {
      result: "PASS",
      stage: "complete",
      scenarios: scenarioNames,
      fileFetches: fileFetchCount,
      storage: "real Playwright WebKit IndexedDB with injected put failures",
      limitations: [
        "Runs on Linux Playwright WebKit, not native iOS Safari.",
        "QuotaExceededError is injected at IDBObjectStore.put; it is not a physical device quota exhaustion.",
        "Interrupted download retries from the beginning; byte-range resume is not implemented or claimed."
      ]
    };
  } catch (error) {
    return {
      result: "FAIL",
      stage,
      errorName: error && error.name || "UnknownError",
      errorMessage: error && error.message || String(error),
      errorStack: error && error.stack || null,
      scenarios: scenarioNames
    };
  } finally {
    IDBObjectStore.prototype.put = originalPut;
    window.fetch = originalFetch;
    try {
      if (storageDescriptor) {
        Object.defineProperty(navigator, "storage", storageDescriptor);
      } else {
        delete navigator.storage;
      }
    } catch (_) {}
    await clearFixtureState().catch(() => {});
  }
}
