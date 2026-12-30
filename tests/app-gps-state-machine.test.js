"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const appPath = process.argv[2];
if (!appPath) throw new Error("Usage: node app-gps-state-machine.test.js <js/app.js>");
const source = fs.readFileSync(appPath, "utf8");

function sliceBetween(a, b) {
  const start = source.indexOf(a);
  const end = source.indexOf(b, start + a.length);
  assert.ok(start >= 0 && end > start, "missing source block " + a);
  return source.slice(start, end);
}
const permissionCode = sliceBetween("  function applyGpsPermissionState(permissionState)", "  function refreshBootProbe(startupKind)");
const gpsCode = sliceBetween("  function setGpsState(nextState)", "  function handleGpsPosition(raw){");

let now = 100000;
const intervals = new Map();
const permissionListeners = [];
const statuses = [];
const elements = {
  stopGpsBtn: { disabled: true },
  gpsWatchStatus: { textContent: "" },
  locateBtn: { setAttribute(name, value) { this[name] = value; } }
};
let watchStarts = 0, watchStops = 0, latestError = null, latestUpdate = null;
let mapInteractionResets = 0;
const permission = {
  state: "prompt",
  addEventListener(name, fn) { assert.equal(name, "change"); permissionListeners.push(fn); },
  removeEventListener(name, fn) {
    const i = permissionListeners.indexOf(fn);
    if (i >= 0) permissionListeners.splice(i, 1);
  }
};
const context = {
  watching: false,
  safeModeFirstGpsFixPending: false,
  gpsPermissionDenied: false,
  gpsState: "idle",
  userWantsGps: false,
  gpsPermissionApiState: "unknown",
  gpsPermissionObject: null,
  gpsPermissionChangeHandler: null,
  gpsLastActivityAt: 0,
  gpsWatchStartedAt: 0,
  gpsLastWatchdogRestartAt: 0,
  gpsWatchdogTimer: null,
  gpsDiagnosticState: {
    callbacks: 0, accepted: 0, rejected: 0, lastAgeMs: null, accuracyM: null,
    lastErrorCode: null, permission: "prompt", branch: "none", state: "idle"
  },
  graph: { region: null },
  gpsFilter: { reset() {} },
  progressMonitor: {},
  NaviNavigation: { createProgressMonitor() { return {}; } },
  NaviGPS: {
    start(onUpdate, onError) {
      watchStarts++;
      latestUpdate = onUpdate;
      latestError = onError;
      return true;
    },
    stop() { watchStops++; }
  },
  NaviMapLibre: {
    isReady() { return true; },
    resetUserInteraction() { mapInteractionResets++; },
    setGpsFollowEnabled() {},
    centerOnGps() { return true; }
  },
  navigator: {
    geolocation: {},
    permissions: { async query() { return permission; } }
  },
  document: {
    visibilityState: "visible",
    listeners: {},
    addEventListener(name, fn) { this.listeners[name] = fn; }
  },
  Date: { now() { return now; } },
  Number, String, Math, Object, Array, Promise, JSON, Error,
  setInterval(fn, ms) { const id = intervals.size + 1; intervals.set(id, {fn, ms}); return id; },
  clearInterval(id) { intervals.delete(id); },
  status(message) { statuses.push(message); },
  $(id) { return elements[id] || (elements[id] = { textContent: "", disabled: false, setAttribute() {} }); },
  publishGpsProbeState() {},
  recordGpsDiagnosticError() {},
  refreshGpsPermissionDiagnostic() {}
};
vm.createContext(context);
vm.runInContext("const GPS_WATCHDOG_INTERVAL_MS=5000, GPS_WATCHDOG_STALE_MS=20000, GPS_WATCHDOG_RESTART_LIMIT_MS=30000; const GPS_PERMISSION_GUIDANCE=\"位置情報が許可されていません。設定アプリ→プライバシーとセキュリティ→位置情報サービス→Safari で許可してください\";\n" + permissionCode + "\n" + gpsCode + "\nfunction handleGpsPosition(raw) { recordGpsWatchSignal({ accepted: true }); }", context, { filename: "app.js GPS state machine" });

(async () => {
  // Starts in requesting, then permission denial fully stops the watch.
  context.startGpsWatch();
  assert.equal(context.gpsState, "requesting");
  assert.equal(context.watching, true);
  assert.equal(elements.stopGpsBtn.disabled, false);
  assert.ok(statuses.includes("GPS測位を要求しました（許可待ち）"));
  await Promise.resolve();
  latestError({ code: 1 });
  assert.equal(context.watching, false);
  assert.equal(context.gpsState, "denied");
  assert.equal(elements.stopGpsBtn.disabled, true);
  assert.equal(elements.gpsWatchStatus.textContent, "GPS停止中 · 位置情報が許可されていません");
  assert.ok(statuses.at(-1).startsWith("位置情報が許可されていません。設定アプリ"));

  // If the permission API still says prompt, ◎ can retry the watch.
  context.gpsPermissionApiState = "prompt";
  context.locateCurrentPosition();
  assert.equal(watchStarts, 2);
  assert.equal(context.watching, true);
  assert.equal(context.gpsState, "requesting");

  // Timeout/unavailable state keeps the active watch; the next accepted fix becomes active.
  latestError({ code: 3 });
  assert.equal(context.watching, true);
  assert.equal(context.gpsState, "waiting-signal");
  assert.equal(elements.gpsWatchStatus.textContent, "GPS信号を待っています");
  context.recordGpsWatchSignal({ accepted: true });
  assert.equal(context.gpsState, "active");
  assert.equal(elements.gpsWatchStatus.textContent, "GPS測位中");

  // Permissions API denied blocks repeated starts; changing to granted resumes when desired.
  permission.state = "denied";
  await context.refreshGpsPermissionDiagnostic();
  assert.equal(context.gpsState, "denied");
  assert.equal(context.watching, false);
  const startsBeforeDeniedTap = watchStarts;
  context.locateCurrentPosition();
  assert.equal(watchStarts, startsBeforeDeniedTap);
  permission.state = "granted";
  permissionListeners.slice().forEach(fn => fn());
  assert.equal(context.watching, true);
  assert.equal(context.gpsState, "requesting");
  assert.equal(watchStarts, startsBeforeDeniedTap + 1);

  // Explicit stop clears user intent; a later permission event must not auto-restart.
  context.stopGpsWatch(false);
  assert.equal(context.userWantsGps, false);
  assert.equal(context.gpsState, "idle");
  const startsBeforeStopResume = watchStarts;
  permission.state = "granted";
  permissionListeners.slice().forEach(fn => fn());
  assert.equal(watchStarts, startsBeforeStopResume);
  assert.equal(context.watching, false);

  // Watchdog: first restart at 20 seconds, then no more than once per 30 seconds.
  now = 200000;
  permission.state = "prompt";
  context.gpsPermissionApiState = "prompt";
  context.startGpsWatch();
  assert.equal(intervals.size, 1);
  const startsBeforeWatchdog = watchStarts;
  const tick = [...intervals.values()][0].fn;
  now = 220000;
  tick();
  assert.equal(watchStarts, startsBeforeWatchdog + 1);
  assert.equal(context.watching, true);
  const countAfterFirstRestart = watchStarts;
  now = 249999;
  tick();
  assert.equal(watchStarts, countAfterFirstRestart);
  now = 250000;
  tick();
  assert.equal(watchStarts, countAfterFirstRestart + 1);

  // Returning to visible after 30 seconds also restarts; hidden state does not.
  const countAfterSecondRestart = watchStarts;
  now = 270000;
  context.document.visibilityState = "hidden";
  context.document.listeners.visibilitychange();
  assert.equal(watchStarts, countAfterSecondRestart);
  now = 280001;
  context.document.visibilityState = "visible";
  context.document.listeners.visibilitychange();
  assert.equal(watchStarts, countAfterSecondRestart + 1);

  // Manual stop cancels the watchdog timer and clears all restart intent.
  context.stopGpsWatch(false);
  assert.equal(intervals.size, 0);
  const beforeFinalPermissionChange = watchStarts;
  permission.state = "granted";
  permissionListeners.slice().forEach(fn => fn());
  assert.equal(watchStarts, beforeFinalPermissionChange);

  // Normal regional startup does not reset the Safe Mode first-fix camera state.
  context.graph.region = "chiba";
  context.startGpsWatch();
  assert.equal(context.safeModeFirstGpsFixPending, false);
  context.stopGpsWatch(false);

  console.log("PASS: permission denied cleanup, ◎ retry, timeout retention, next-fix active, permission granted auto-resume, manual stop opt-out, watchdog 20s/30s cap, visibility resume, normal-mode initialization");
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
