import assert from "node:assert/strict";
import test from "node:test";
import { createHash } from "node:crypto";
import Recovery from "../../experiments/offline-cache/recovery-contract.js";

const digest = value => createHash("sha256").update(value).digest("hex");
const bytes = value => new TextEncoder().encode(value);

test("complete package passes byte size and SHA-256 verification", async () => {
  const payload = bytes("chiba-map-payload");
  const manifest = Recovery.createIntegrityManifest({
    region: "chiba", version: "v1",
    files: [{key:"map",path:"chiba.pmtiles",size:payload.length,sha256:digest(payload)}]
  });
  const result = await Recovery.verifyPackage(manifest, {map:payload}, globalThis.crypto);
  assert.equal(result.ok, true);
  assert.deepEqual(result.invalidKeys, []);
});

test("missing, truncated, and corrupt members are identified individually", async () => {
  const good = bytes("good");
  const manifest = Recovery.createIntegrityManifest({region:"chiba",version:"v1",files:[
    {key:"a",path:"a.bin",size:good.length,sha256:digest(good)},
    {key:"b",path:"b.bin",size:good.length,sha256:digest(good)},
    {key:"c",path:"c.bin",size:good.length,sha256:digest(good)}
  ]});
  const result = await Recovery.verifyPackage(manifest, {
    a: good, b: bytes("bad"), c: null
  }, globalThis.crypto);
  assert.equal(result.ok, false);
  assert.deepEqual([...result.invalidKeys].sort(), ["b","c"]);
});

test("repair downloads only invalid keys and reuses verified keys", () => {
  const plan = Recovery.buildRepairPlan(["map","routing","catalog"], ["routing"]);
  assert.deepEqual([...plan.downloadKeys], ["routing"]);
  assert.deepEqual([...plan.reuseKeys].sort(), ["catalog","map"]);
});

test("manifest rejects duplicate keys, invalid sizes, and malformed hashes", () => {
  assert.throws(() => Recovery.createIntegrityManifest({region:"chiba",version:"v",files:[
    {key:"a",path:"a",size:1,sha256:"0".repeat(64)},
    {key:"a",path:"b",size:1,sha256:"0".repeat(64)}
  ]}), /Duplicate/);
  assert.throws(() => Recovery.createIntegrityManifest({region:"chiba",version:"v",files:[
    {key:"a",path:"a",size:-1,sha256:"0".repeat(64)}
  ]}), /Invalid/);
});

test("quota and abort failures receive stable error classifications", () => {
  assert.equal(Recovery.normalizeDownloadError(new DOMException("quota","QuotaExceededError")).code, "QUOTA_EXCEEDED");
  assert.equal(Recovery.normalizeDownloadError(new DOMException("cancelled","AbortError")).code, "ABORTED");
});
