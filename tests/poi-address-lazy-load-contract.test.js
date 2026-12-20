const assert = require("node:assert/strict");

function createLoader(loadAsset) {
  const values = new Map();
  const inFlight = new Map();
  const parseCounts = new Map();
  async function get(key) {
    if (values.has(key)) return values.get(key);
    if (inFlight.has(key)) return inFlight.get(key);
    const promise = (async () => {
      const blob = await loadAsset(key);
      if (!blob) throw new Error("missing:" + key);
      parseCounts.set(key, (parseCounts.get(key) || 0) + 1);
      const value = JSON.parse(blob);
      values.set(key, value);
      return value;
    })();
    inFlight.set(key, promise);
    try { return await promise; }
    finally { if (inFlight.get(key) === promise) inFlight.delete(key); }
  }
  return { get, values, inFlight, parseCounts };
}

(async () => {
  let calls = 0;
  const loader = createLoader(async key => {
    calls++;
    await new Promise(resolve => setImmediate(resolve));
    return JSON.stringify([{ id: key + "-1" }, { id: key + "-2" }]);
  });

  const [a, b, c] = await Promise.all([
    loader.get("chiba-poi"), loader.get("chiba-poi"), loader.get("chiba-poi")
  ]);
  assert.strictEqual(a, b);
  assert.strictEqual(b, c);
  assert.equal(calls, 1, "concurrent requests share a single fetch");
  assert.equal(loader.parseCounts.get("chiba-poi"), 1, "concurrent requests parse once");
  assert.deepEqual(a.map(x => x.id), ["chiba-poi-1", "chiba-poi-2"], "input order is preserved");
  assert.strictEqual(await loader.get("chiba-poi"), a, "repeat lookup reuses parsed data");

  let tries = 0;
  const retryLoader = createLoader(async key => {
    tries++;
    if (tries === 1) throw new Error("network down");
    return JSON.stringify([{ id: key }]);
  });
  await assert.rejects(retryLoader.get("chiba-addresses"), /network down/);
  assert.equal(retryLoader.inFlight.size, 0, "failed in-flight promise is cleared for retry");
  const retry = await retryLoader.get("chiba-addresses");
  assert.equal(tries, 2);
  assert.equal(retry[0].id, "chiba-addresses");

  const missingLoader = createLoader(async () => null);
  await assert.rejects(missingLoader.get("chiba-poi"), /missing/);
  assert.equal(missingLoader.values.size, 0, "missing asset does not become loaded");

  console.log("PASS: lazy-load contract single-flight, cached reuse, ordered results, retry and missing asset");
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
