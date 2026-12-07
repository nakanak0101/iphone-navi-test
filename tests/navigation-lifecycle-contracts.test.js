import assert from "node:assert/strict";
import { bindTrackLifecycle, createNavigationTimings, createTrackLifecycle } from "../experiments/navigation-lifecycle.js";

const gaps = [];
const lifecycle = createTrackLifecycle(gap => gaps.push(gap));
assert.equal(lifecycle.state, "idle");
assert.equal(lifecycle.start(), true);
assert.equal(lifecycle.start(), false);
assert.equal(lifecycle.segmentId, 1);
assert.equal(lifecycle.interrupt("permission-lost"), true);
assert.equal(lifecycle.state, "paused");
assert.equal(lifecycle.segmentId, 2);
assert.equal(lifecycle.interruptionReason, "permission-lost");
assert.equal(lifecycle.resume(), true);
assert.equal(lifecycle.segmentId, 2, "resume continues the new segment; it must not add a second gap");
assert.equal(lifecycle.stop(), true);
assert.equal(lifecycle.state, "stopped");
assert.deepEqual(gaps.map(g => g.reason), ["permission-lost", "user-stop"]);

const listeners = new Map();
const target = {
  visibilityState: "visible",
  addEventListener(type, cb) { listeners.set(type, cb); },
  removeEventListener(type) { listeners.delete(type); }
};
const browserLife = createTrackLifecycle();
browserLife.start();
const unbind = bindTrackLifecycle(target, browserLife);
listeners.get("pagehide")();
assert.equal(browserLife.state, "paused");
assert.equal(browserLife.interruptionReason, "pagehide");
assert.equal(unbind instanceof Function, true);
unbind();
assert.equal(listeners.size, 0);

let clock = 10;
const timings = createNavigationTimings(() => clock);
timings.mark("restore-start", { bytes: 1024 });
clock = 28;
timings.mark("restore-end");
assert.deepEqual(timings.measure("restore-start", "restore-end"),
  { durationMs: 18, start: "restore-start", end: "restore-end" });
assert.equal(timings.measure("missing", "restore-end"), null);
const snapshot = timings.snapshot();
assert.equal(snapshot.marks["restore-start"].bytes, 1024);
assert.match(snapshot.jsHeap.scope, /not total iOS WebKit process memory/);
console.log("navigation-lifecycle-contracts: PASS");
