// Browser-independent GPS track lifecycle helpers.
// This module is intentionally not loaded by the production PWA yet.
export function createTrackLifecycle(onGap = () => {}) {
  let state = "idle";
  let reason = null;
  let segment = 0;
  const notifyGap = (why) => {
    reason = String(why || "interrupted");
    if (state === "recording") {
      segment++;
      onGap({ segmentId: segment, reason });
      state = "paused";
    }
  };
  return {
    get state() { return state; },
    get segmentId() { return segment; },
    get interruptionReason() { return reason; },
    start() {
      if (state === "recording") return false;
      if (state === "idle" || state === "stopped") segment++;
      state = "recording";
      reason = null;
      return true;
    },
    pause(why = "user-pause") {
      if (state !== "recording") return false;
      notifyGap(why);
      return true;
    },
    resume() {
      if (state !== "paused") return false;
      state = "recording";
      reason = null;
      return true;
    },
    interrupt(why) {
      if (state !== "recording") return false;
      notifyGap(why);
      return true;
    },
    stop() {
      if (state === "idle" || state === "stopped") return false;
      if (state === "recording") notifyGap("user-stop");
      state = "stopped";
      return true;
    }
  };
}

export function bindTrackLifecycle(target, lifecycle) {
  if (!target || typeof target.addEventListener !== "function") {
    throw new TypeError("event target must support addEventListener");
  }
  if (!lifecycle || typeof lifecycle.interrupt !== "function") {
    throw new TypeError("lifecycle must support interrupt");
  }
  const onPageHide = () => lifecycle.interrupt("pagehide");
  const onHidden = () => {
    if (target.visibilityState === "hidden") lifecycle.interrupt("visibility-hidden");
  };
  target.addEventListener("pagehide", onPageHide);
  target.addEventListener("visibilitychange", onHidden);
  return () => {
    target.removeEventListener("pagehide", onPageHide);
    target.removeEventListener("visibilitychange", onHidden);
  };
}

export function createNavigationTimings(now = () => globalThis.performance?.now?.() ?? Date.now()) {
  const marks = Object.create(null);
  return {
    mark(name, details = {}) {
      if (typeof name !== "string" || !name.trim()) throw new TypeError("mark name required");
      marks[name] = { atMs: now(), ...details };
      return marks[name];
    },
    measure(startName, endName) {
      const start = marks[startName], end = marks[endName];
      if (!start || !end || !Number.isFinite(start.atMs) || !Number.isFinite(end.atMs) || end.atMs < start.atMs) return null;
      return { durationMs: end.atMs - start.atMs, start: startName, end: endName };
    },
    snapshot() {
      const memory = globalThis.performance?.memory;
      return {
        marks: structuredClone(marks),
        jsHeap: memory && Number.isFinite(memory.usedJSHeapSize)
          ? { usedBytes: memory.usedJSHeapSize, limitBytes: Number.isFinite(memory.jsHeapSizeLimit) ? memory.jsHeapSizeLimit : null, scope: "JavaScript heap only; not total iOS WebKit process memory" }
          : { available: false, scope: "JavaScript heap measurement unavailable; not total iOS WebKit process memory" }
      };
    }
  };
}
