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
  const dbPrototype = IDBDatabase.prototype;
  const originalTransaction = dbPrototype.transaction;
  const idbDiagnostics = [];
  const idbFactoryPrototype = Object.getPrototypeOf(indexedDB);
  const originalOpen = idbFactoryPrototype.open;
  const isolatedDbName = "iphone-navi-fault-injection-v1";
  let storageManager = navigator.storage || null;
  const originalEstimate = storageManager?.estimate;
  const estimateOwnDescriptor = storageManager
    ? Object.getOwnPropertyDescriptor(storageManager, "estimate") : null;
  let activePackage = null;
  let quota = { usage: 0, quota: 1024 * 1024 };
  let fileFetchCount = 0;
  const fileFetchRequests = [];
  const progressEvents = [];
  let interruptPoiOnce = false;
  let stage = "setup";

  function installStorageEstimate() {
    if (!storageManager || typeof originalEstimate !== "function") {
      throw new Error("StorageManager.estimate is unavailable in this WebKit build");
    }
    Object.defineProperty(storageManager, "estimate", {
      configurable: true,
      value: async () => ({ ...quota })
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
        fileFetchRequests.push({url:url.href,packageVersion:activePackage.version});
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
        const isPreviousGeneration = activePackage.version.startsWith("old-fi-");
        const bytes = isPreviousGeneration
          ? new Uint8Array([111, 108, 100, 33])
          : url.pathname.endsWith("/routing.bin")
            ? new Uint8Array([1, 2, 3, 4])
            : new Uint8Array([5, 6, 7, 8]);
        // Use the same minimal fetch-response shape for every fixture generation.
        // A native Response.blob() creates a WebKit-backed Blob that this
        // Linux WebKit IndexedDB test build cannot persist reliably.
        const blob = new Blob([bytes], { type: "application/octet-stream" });
        return {
          ok: true,
          status: 200,
          body: null,
          headers: { get: name => name.toLowerCase() === "content-type"
            ? "application/octet-stream" : null },
          blob: async () => blob
        };
      }
      return originalFetch(input, options);
    };
  }

  async function openDb() {
    return new Promise((resolve, reject) => {
      const request = indexedDB.open("iphone-navi", 2);
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error || new Error("IndexedDB open failed"));
      request.onblocked = () => reject(new Error("IndexedDB open was blocked"));
    });
  }

  async function readKeys() {
    const db = await openDb();
    try {
      return await new Promise((resolve, reject) => {
        const tx = db.transaction("assets", "readonly");
        const request = tx.objectStore("assets").getAllKeys();
        request.onsuccess = () => resolve(request.result.map(String));
        request.onerror = () => reject(request.error || new Error("getAllKeys failed"));
        tx.onabort = () => reject(tx.error || new Error("read transaction aborted"));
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
    if (!fixtureKeys.length) return;
    const db = await openDb();
    try {
      await new Promise((resolve, reject) => {
        const tx = db.transaction("assets", "readwrite");
        const store = tx.objectStore("assets");
        fixtureKeys.forEach(key => store.delete(key));
        tx.oncomplete = resolve;
        tx.onerror = () => reject(tx.error || new Error("fixture cleanup failed"));
        tx.onabort = () => reject(tx.error || new Error("fixture cleanup aborted"));
      });
    } finally {
      db.close();
    }
  }

  async function installPreviousGeneration(label) {
    stage = "seed-old-generation-" + label;
    stage = "seed-" + label + ":remove-existing";
    await manager.remove("chiba").catch(() => {});
    const version = "old-fi-" + label;
    stage = "seed-" + label + ":install-fetch";
    installFetch(makePackage(version));
    quota = { usage: 0, quota: 1024 * 1024 };
    stage = "seed-" + label + ":download";
    progressEvents.length = 0;
    let result;
    try {
      result = await manager.download("chiba", progress => progressEvents.push({...progress}));
    } catch (error) {
      const message = error && error.message != null ? String(error.message) : String(error);
      throw new Error("Seed download failed: " + message + "; " + JSON.stringify({
        fileFetchCount, fileFetchRequests, progressEvents, idbDiagnostics
      }));
    }
    assert(result && result.files === 2, "Could not install previous-generation fixture");
    stage = "seed-" + label + ":read-manifest";
    const manifest = await manager.installed("chiba");
    assert(manifest && manifest.version === version, "Previous fixture manifest did not commit");
    stage = "seed-" + label + ":read-asset";
    const asset = await manager.getAsset("chiba", "routing");
    assert(asset && await asset.text() === "old!",
      "Previous fixture routing asset is not readable");
    return { version };
  }

  async function assertPreviousGeneration(previous, label) {
    stage = "assert-old-generation-" + label;
    const manifest = await manager.installed("chiba");
    assert(manifest && manifest.version === previous.version,
      label + ": previous manifest was replaced after a failed download");
    const blob = await manager.getAsset("chiba", "routing");
    assert(blob && await blob.text() === "old!",
      label + ": previous generation's asset is no longer readable");
  }

  async function assertNoNewFixtureAssets(version, label) {
    stage = "assert-new-generation-cleanup-" + label;
    const keys = await readKeys();
    assert(!keys.some(key => key.startsWith("region:chiba:" + version + ":")),
      label + ": incomplete new-generation assets were not cleaned");
  }

  try {
    stage = "isolate-indexeddb-database";
    if (!idbFactoryPrototype || typeof originalOpen !== "function") {
      throw new Error("IndexedDB factory open method is unavailable");
    }
    Object.defineProperty(idbFactoryPrototype, "open", {
      configurable: true,
      writable: true,
      value: function(name, version) {
        return originalOpen.call(this, name === "iphone-navi" ? isolatedDbName : name, version);
      }
    });
    stage = "install-indexeddb-diagnostics";
    dbPrototype.transaction = function(...args) {
      const tx = originalTransaction.apply(this, args);
      try {
        tx.addEventListener("error", () => idbDiagnostics.push({
          database: this.name, mode: tx.mode, event: "error",
          errorName: tx.error?.name || null,
          errorMessage: tx.error?.message || null,
          errorCode: tx.error?.code ?? null
        }));
        tx.addEventListener("abort", () => idbDiagnostics.push({
          database: this.name, mode: tx.mode, event: "abort",
          errorName: tx.error?.name || null,
          errorMessage: tx.error?.message || null,
          errorCode: tx.error?.code ?? null
        }));
      } catch (_) {}
      return tx;
    };
    stage = "install-indexeddb-request-diagnostics";
    IDBObjectStore.prototype.put = function(value, key) {
      const request = originalPut.call(this, value, key);
      try {
        request.addEventListener("error", event => {
          const target = event.target || request;
          idbDiagnostics.push({
            database: this.transaction?.db?.name || null,
            store: this.name,
            operation: "put",
            key: typeof key === "string" ? key : String(key),
            errorName: target.error?.name || null,
            errorMessage: target.error?.message || null,
            errorCode: target.error?.code ?? null,
            errorResult: target.error == null ? String(target.error) : null
          });
        });
      } catch (_) {}
      return request;
    };
    stage = "indexeddb-smoke-manager-open";
    await manager.installed("chiba");
    stage = "indexeddb-smoke-open";
    const smokeDb = await openDb();
    assert(smokeDb.objectStoreNames.contains("assets"),
      "The isolated IndexedDB database did not create the expected assets store");
    smokeDb.close();

    // Check Blob structured-clone persistence independently of NaviDataManager.
    // Some Linux WebKit builds reject Blob/File payloads in IndexedDB; do not
    // misreport that engine limitation as an app transaction regression.
    stage = "probe-standalone-blob-indexeddb";
    const blobProbeName = isolatedDbName + "-blob-capability";
    let blobProbeDb = null;
    let blobPersistence = { supported: false, errorName: null, errorMessage: null };
    try {
      blobProbeDb = await new Promise((resolve, reject) => {
        const request = originalOpen.call(indexedDB, blobProbeName, 1);
        request.onupgradeneeded = () => request.result.createObjectStore("probe");
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error || new Error("Blob probe database open failed"));
        request.onblocked = () => reject(new Error("Blob probe database open blocked"));
      });
      const probeBlob = new Blob([new Uint8Array([98, 108, 111, 98])], {
        type: "application/octet-stream"
      });
      await new Promise((resolve, reject) => {
        const tx = blobProbeDb.transaction("probe", "readwrite");
        tx.objectStore("probe").put(probeBlob, "blob");
        tx.oncomplete = resolve;
        tx.onerror = () => reject(tx.error || new Error("Blob probe write failed"));
        tx.onabort = () => reject(tx.error || new Error("Blob probe write aborted"));
      });
      const roundTrip = await new Promise((resolve, reject) => {
        const tx = blobProbeDb.transaction("probe", "readonly");
        const request = tx.objectStore("probe").get("blob");
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error || new Error("Blob probe read failed"));
        tx.onabort = () => reject(tx.error || new Error("Blob probe read aborted"));
      });
      assert(roundTrip instanceof Blob, "IndexedDB Blob round-trip returned a non-Blob value");
      assert(await roundTrip.text() === "blob", "IndexedDB Blob round-trip content mismatch");
      blobPersistence = { supported: true, errorName: null, errorMessage: null };
    } catch (error) {
      blobPersistence = {
        supported: false,
        errorName: error && error.name || "UnknownError",
        errorMessage: error && error.message != null ? String(error.message) : String(error)
      };
    } finally {
      try { blobProbeDb?.close(); } catch (_) {}
      await new Promise(resolve => {
        const request = originalOpen.call(indexedDB, blobProbeName);
        request.onsuccess = () => {
          request.result.close();
          const deletion = indexedDB.deleteDatabase(blobProbeName);
          deletion.onsuccess = deletion.onerror = deletion.onblocked = resolve;
        };
        request.onerror = request.onblocked = resolve;
      });
    }
    if (!blobPersistence.supported) {
      return {
        result: "BLOCKED",
        stage: "standalone-blob-indexeddb-capability",
        errorName: blobPersistence.errorName,
        errorMessage: blobPersistence.errorMessage,
        scenarios: [],
        limitations: [
          "Standalone Blob structured-clone persistence failed in this Linux Playwright WebKit build.",
          "App-level IndexedDB Blob transaction fault scenarios were not run; this is an environment capability blocker, not a pass.",
          "Native iOS Safari must be measured separately."
        ]
      };
    }

    stage = "install-storage-estimate-override";
    installStorageEstimate();

    // 1. A known insufficient quota must stop before any regional file transfer.
    const previousQuota = await installPreviousGeneration("quota");
    stage = "quota-preflight";
    const quotaVersion = "fi-quota";
    installFetch(makePackage(quotaVersion));
    quota = { usage: 90, quota: 97 };
    fileFetchCount = 0;
    let quotaError = null;
    try { await manager.download("chiba"); } catch (error) { quotaError = error; }
    assert(quotaError && String(quotaError.message).includes("保存容量が不足"),
      "Known insufficient storage did not reject the download; got " +
      (quotaError ? [quotaError.name, quotaError.message, String(quotaError)].
        map(value => String(value)).join(" / ") : "no error"));
    assert(fileFetchCount === 0, "Quota preflight fetched regional bytes before rejecting");
    await assertPreviousGeneration(previousQuota, "quota preflight");
    scenarioNames.push("known-quota-insufficient:PASS");

    // 2. A quota-like write failure on the second file must roll back the partial generation.
    const previousAsset = await installPreviousGeneration("asset-write");
    stage = "asset-write-failure";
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
    await assertPreviousGeneration(previousAsset, "asset write failure");
    await assertNoNewFixtureAssets(assetVersion, "asset write failure");
    scenarioNames.push("asset-write-quota-failure:PASS");

    // 3. A failed manifest commit must leave the previous manifest and assets intact.
    const previousManifest = await installPreviousGeneration("manifest-commit");
    stage = "manifest-commit-failure";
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
    await assertPreviousGeneration(previousManifest, "manifest commit failure");
    await assertNoNewFixtureAssets(manifestVersion, "manifest commit failure");
    scenarioNames.push("manifest-commit-failure:PASS");

    // 4. A mid-stream interruption cleans the partial generation; a fresh retry commits cleanly.
    const previousRetry = await installPreviousGeneration("retry");
    stage = "stream-interruption";
    const retryVersion = "fi-retry";
    installFetch(makePackage(retryVersion));
    interruptPoiOnce = true;
    let interruptedError = null;
    try { await manager.download("chiba"); } catch (error) { interruptedError = error; }
    assert(interruptedError, "Injected mid-stream interruption unexpectedly succeeded");
    await assertPreviousGeneration(previousRetry, "interrupted download");
    await assertNoNewFixtureAssets(retryVersion, "interrupted download");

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
    scenarioNames.push("stream-interruption-cleanup-and-retry:PASS");

    stage = "success-cleanup";
    await manager.remove("chiba");
    return {
      result: "PASS",
      stage: "complete",
      scenarios: scenarioNames,
      fileFetches: fileFetchCount,
      storage: "real Playwright WebKit IndexedDB with injected put failures",
      isolatedDatabase: isolatedDbName,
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
      errorMessage: error && error.message != null ? String(error.message) : String(error),
      errorCode: error && error.code != null ? error.code : null,
      errorProperties: error ? Object.getOwnPropertyNames(error).reduce((out, key) => { try { out[key] = String(error[key]); } catch (_) {} return out; }, {}) : null,
      errorStack: error && error.stack || null,
      diagnostics: {
        fileFetchCount, fileFetchRequests, progressEvents,
        idbDiagnostics: idbDiagnostics.slice(-20)
      },
      scenarios: scenarioNames
    };
  } finally {
    IDBObjectStore.prototype.put = originalPut;
    dbPrototype.transaction = originalTransaction;
    window.fetch = originalFetch;
    try {
      if (storageManager) {
        if (estimateOwnDescriptor) {
          Object.defineProperty(storageManager, "estimate", estimateOwnDescriptor);
        } else {
          delete storageManager.estimate;
        }
      }
    } catch (_) {}
    await clearFixtureState().catch(() => {});
    try {
      Object.defineProperty(idbFactoryPrototype, "open", {
        configurable: true,
        writable: true,
        value: originalOpen
      });
    } catch (_) {}
  }
}
