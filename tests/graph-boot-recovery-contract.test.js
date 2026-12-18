"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const appPath = process.argv[2];
if (!appPath) throw new Error("Usage: node graph-boot-recovery-contract.test.js <app.js>");
const source = fs.readFileSync(appPath, "utf8");
const start = source.indexOf('const GRAPH_BOOT_MARKER_KEY = "iphone-navi:graph-boot:v1";');
const end = source.indexOf('  $("destinationInput").value="千葉駅";', start);
assert(start >= 0 && end > start, "production Safe Mode helper block must be present");
const helpers = source.slice(start, end);

function makeStorage() {
  const values = new Map();
  return {
    failSet: false,
    failRemove: false,
    getItem(key) { return values.has(key) ? values.get(key) : null; },
    setItem(key, value) {
      if (this.failSet) throw new Error("quota denied");
      values.set(key, value);
    },
    removeItem(key) {
      if (this.failRemove) throw new Error("storage denied");
      values.delete(key);
    },
    has(key) { return values.has(key); }
  };
}

function create(storage) {
  const documentEvents = {}, windowEvents = {}, elements = new Map();
  const document = {
    visibilityState: "visible",
    documentElement: { dataset: { buildId: "contract-test" } },
    addEventListener(name, fn) { documentEvents[name] = fn; }
  };
  const window = { addEventListener(name, fn) { windowEvents[name] = fn; } };
  const context = {
    localStorage: storage, document, window, Date, JSON, Number, Object, String, Math, Map,
    status() {},
    $: id => {
      if (!elements.has(id)) elements.set(id, { hidden: false, disabled: false, textContent: "" });
      return elements.get(id);
    }
  };
  vm.createContext(context);
  const apiSource = [
    "globalThis.api = {",
    "readGraphBootAttempt, beginGraphBootAttempt, setGraphBootPhase,",
    "clearGraphBootAttempt, readGraphBootFailureCount, recordGraphBootFailure,",
    "consumeGraphBootUserInterruption, markGraphBootUserInterrupted,",
    "graphBootSafeModeMessage, state: () => ({ graphBootAttempt, graphBootSafeMode })",
    "};"
  ].join("\n");
  vm.runInContext(helpers + "\n" + apiSource, context);
  return { api: context.api, document, documentEvents, windowEvents };
}
const markerKey = "iphone-navi:graph-boot:v1";
const failureKey = "iphone-navi:graph-boot-failures:v1";
const readMarker = storage => JSON.parse(storage.getItem(markerKey));

// Normal close: hidden alone is not enough; pagehide confirms a real departure.
{
  const storage = makeStorage(), first = create(storage);
  first.api.beginGraphBootAttempt("chiba");
  first.api.setGraphBootPhase("parse");
  first.document.visibilityState = "hidden";
  first.documentEvents.visibilitychange();
  let marker = readMarker(storage);
  assert(marker.visibilityHiddenAt > 0);
  assert.equal(marker.interruptedByUser, false);
  first.windowEvents.pagehide();
  marker = readMarker(storage);
  assert.equal(marker.interruptedByUser, true);
  assert.equal(marker.interruptionSignal, "visibilitychange+pagehide");

  const next = create(storage);
  const prior = next.api.readGraphBootAttempt();
  assert.equal(next.api.consumeGraphBootUserInterruption(prior), true);
  assert.equal(storage.has(markerKey), false);
  assert.equal(next.api.readGraphBootFailureCount(), 0);
}

// A pagehide that enters the back-forward cache is not a confirmed user cancellation.
{
  const storage = makeStorage(), h = create(storage);
  h.api.beginGraphBootAttempt("chiba");
  h.windowEvents.pagehide({ persisted: true });
  const marker = readMarker(storage);
  assert.equal(marker.interruptedByUser, false);
  const next = create(storage);
  assert.equal(next.api.recordGraphBootFailure(next.api.readGraphBootAttempt()), 1);
}

// Background transition without pagehide retains the crash marker.
{
  const storage = makeStorage(), first = create(storage);
  first.api.beginGraphBootAttempt("chiba");
  first.document.visibilityState = "hidden";
  first.documentEvents.visibilitychange();
  const next = create(storage);
  const marker = next.api.readGraphBootAttempt();
  assert.equal(marker.interruptedByUser, false);
  assert.equal(next.api.recordGraphBootFailure(marker), 1);
  assert.equal(next.api.readGraphBootFailureCount(), 1);
}

// OOM / forced termination with no lifecycle event retains marker and records failure.
{
  const storage = makeStorage(), first = create(storage);
  first.api.beginGraphBootAttempt("chiba");
  first.api.setGraphBootPhase("convert");
  const next = create(storage);
  const marker = next.api.readGraphBootAttempt();
  assert(marker);
  assert.equal(marker.interruptedByUser, false);
  assert.equal(next.api.recordGraphBootFailure(marker), 1);
}

// Second distinct failed attempt shows recovery guidance, but does not enable CSR.
{
  const storage = makeStorage();
  storage.setItem(failureKey, "1");
  const attempt = create(storage);
  attempt.api.beginGraphBootAttempt("chiba");
  const marker = readMarker(storage);
  assert.equal(marker.failureCount, 2);
  assert.equal(attempt.api.recordGraphBootFailure(marker), 2);
  const message = attempt.api.graphBootSafeModeMessage("Safe Mode");
  assert(message.includes("2回"));
  assert(message.includes("削除して再ダウンロード"));
  assert(message.includes("CSR方式は実験フラグがON"));
}

// Success clears marker and count; no stale warning next launch.
{
  const storage = makeStorage();
  storage.setItem(failureKey, "2");
  const success = create(storage);
  success.api.beginGraphBootAttempt("chiba");
  success.api.clearGraphBootAttempt();
  assert.equal(storage.has(markerKey), false);
  assert.equal(storage.has(failureKey), false);
}

// Storage errors fail closed and never masquerade as an intentional interruption.
{
  const storage = makeStorage();
  storage.failSet = true;
  const h = create(storage);
  assert.throws(() => h.api.beginGraphBootAttempt("chiba"), /保存領域/);
  assert.equal(h.api.state().graphBootSafeMode, true);
}
{
  const storage = makeStorage(), maker = create(storage);
  maker.api.beginGraphBootAttempt("chiba");
  maker.api.markGraphBootUserInterrupted("pagehide");
  storage.failRemove = true;
  const consumer = create(storage);
  assert.equal(consumer.api.consumeGraphBootUserInterruption(consumer.api.readGraphBootAttempt()), false);
  assert.equal(consumer.api.state().graphBootSafeMode, true);
}

console.log("PASS: user pagehide interruption, hidden-only crash detection, OOM, repeated failures, and storage errors");
