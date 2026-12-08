(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.NaviOfflineRecoveryContract = api;
})(typeof window !== "undefined" ? window : globalThis, function () {
  "use strict";

  function createIntegrityManifest(input) {
    if (!input || typeof input.region !== "string" || !input.region ||
        typeof input.version !== "string" || !input.version ||
        !Array.isArray(input.files) || input.files.length === 0) {
      throw new TypeError("Invalid integrity manifest");
    }
    const seen = new Set();
    const files = input.files.map(file => {
      if (!file || typeof file.key !== "string" || !file.key ||
          typeof file.path !== "string" || !file.path ||
          !Number.isSafeInteger(file.size) || file.size < 0 ||
          typeof file.sha256 !== "string" || !/^[a-f0-9]{64}$/i.test(file.sha256)) {
        throw new TypeError("Invalid integrity manifest file");
      }
      if (seen.has(file.key)) throw new TypeError("Duplicate manifest key: " + file.key);
      seen.add(file.key);
      return Object.freeze({key:file.key,path:file.path,size:file.size,sha256:file.sha256.toLowerCase()});
    });
    return Object.freeze({region:input.region,version:input.version,files:Object.freeze(files)});
  }

  function asBytes(value) {
    if (value == null) return null;
    if (value instanceof ArrayBuffer) return new Uint8Array(value);
    if (ArrayBuffer.isView(value)) return new Uint8Array(value.buffer, value.byteOffset, value.byteLength);
    return null;
  }

  async function verifyPackage(manifestInput, storedRecords, cryptoObject) {
    const manifest = createIntegrityManifest(manifestInput);
    const cryptoApi = cryptoObject || (typeof crypto !== "undefined" ? crypto : null);
    if (!storedRecords || typeof storedRecords !== "object") throw new TypeError("Stored records are required");
    if (!cryptoApi || !cryptoApi.subtle || !cryptoApi.subtle.digest) throw new Error("SHA-256 is unavailable");
    const invalidKeys = [];
    const verifiedKeys = [];
    for (const entry of manifest.files) {
      const bytes = asBytes(storedRecords[entry.key]);
      if (!bytes || bytes.byteLength !== entry.size) {
        invalidKeys.push(entry.key);
        continue;
      }
      const hash = await cryptoApi.subtle.digest("SHA-256", bytes);
      const digest = Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2,"0")).join("");
      if (digest !== entry.sha256) invalidKeys.push(entry.key);
      else verifiedKeys.push(entry.key);
    }
    return Object.freeze({
      ok: invalidKeys.length === 0,
      region: manifest.region,
      version: manifest.version,
      invalidKeys: Object.freeze(invalidKeys),
      verifiedKeys: Object.freeze(verifiedKeys)
    });
  }

  function buildRepairPlan(allKeys, invalidKeys) {
    if (!Array.isArray(allKeys) || !Array.isArray(invalidKeys)) throw new TypeError("Repair keys must be arrays");
    const all = new Set(allKeys);
    const damaged = new Set(invalidKeys);
    for (const key of damaged) if (!all.has(key)) throw new TypeError("Unknown damaged file key: " + key);
    return Object.freeze({
      downloadKeys: Object.freeze(allKeys.filter(key => damaged.has(key))),
      reuseKeys: Object.freeze(allKeys.filter(key => !damaged.has(key)))
    });
  }

  function normalizeDownloadError(error) {
    const name = error && error.name ? error.name : "Error";
    if (name === "AbortError") return Object.freeze({code:"ABORTED",name,message:String(error.message || "Download aborted")});
    if (name === "QuotaExceededError") return Object.freeze({code:"QUOTA_EXCEEDED",name,message:String(error.message || "Storage quota exceeded")});
    return Object.freeze({code:"DOWNLOAD_FAILED",name,message:String(error && error.message ? error.message : error || "Download failed")});
  }

  return Object.freeze({createIntegrityManifest,verifyPackage,buildRepairPlan,normalizeDownloadError});
});
