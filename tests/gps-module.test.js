import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import { resolve } from "node:path";
const appDir = resolve(process.argv[2] || ".");
let nextId = 1;
const watches = new Map();
const cleared = [];
const geo = {
  watchPosition(success, error, options) {
    const id = nextId++;
    watches.set(id, { success, error, options });
    return id;
  },
  clearWatch(id) { cleared.push(id); }
};
const sandbox = { window: {}, navigator: { geolocation: geo }, Date, Number, Math, Error, console };
vm.runInNewContext(readFileSync(resolve(appDir, "js/gps.js"), "utf8"), sandbox,
  { filename: "gps.js" });
const gps = sandbox.window.NaviGPS;
assert.ok(gps, "production GPS module should export NaviGPS");
const updates = [], errors = [];
assert.equal(gps.start(p => updates.push(p), e => errors.push(e)), true);
const firstId = 1, first = watches.get(firstId);
assert.equal(first.options.enableHighAccuracy, true);
assert.equal(first.options.maximumAge, 1000);
assert.equal(first.options.timeout, 15000);
first.success({ timestamp: 1000, coords: { latitude: 35.6, longitude: 140.1,
  accuracy: 8, speed: 4, heading: 90 } });
assert.equal(updates.length, 1);
assert.deepEqual({ lat: updates[0].lat, lon: updates[0].lon, heading: updates[0].heading },
  { lat: 35.6, lon: 140.1, heading: 90 });
assert.equal(gps.current().lat, updates[0].lat);
assert.equal(gps.current().lon, updates[0].lon);
const copy = gps.current(); copy.lat = 0;
assert.equal(gps.current().lat, 35.6, "current() must return a defensive copy");
first.success({ timestamp: 1001, coords: { latitude: 95, longitude: 140,
  accuracy: 8, speed: 0, heading: null } });
assert.equal(errors.length, 1, "invalid GPS coordinates must report an error");
assert.equal(updates.length, 1, "invalid GPS coordinates must not update position");
gps.stop();
assert.deepEqual(cleared, [firstId]);
first.success({ timestamp: 1002, coords: { latitude: 35.7, longitude: 140.2,
  accuracy: 8, speed: 0, heading: null } });
assert.equal(updates.length, 1, "queued callback after stop must be ignored");
assert.equal(gps.current(), null);
assert.equal(gps.start(p => updates.push(p), e => errors.push(e)), true);
const second = watches.get(2);
first.success({ timestamp: 1003, coords: { latitude: 35.8, longitude: 140.3,
  accuracy: 8, speed: 0, heading: null } });
assert.equal(updates.length, 1, "callback from replaced watch must be ignored");
second.success({ timestamp: 1004, coords: { latitude: 35.61, longitude: 140.11,
  accuracy: 4, speed: 2, heading: 91 } });
assert.equal(updates.length, 2);
assert.equal(gps.current().lat, 35.61);
gps.stop();
console.log("gps-module: PASS (production js/gps.js)");
