"use strict";
const assert = require("node:assert/strict");
function distanceBucket(m) {
  if (!Number.isFinite(m) || m < 0) throw new TypeError("invalid distance");
  if (m < 100) return "<100m";
  if (m < 1000) return "<1km";
  if (m < 10000) return "<10km";
  return "10km+";
}
function publicGpsSnapshot(s) {
  return { callbacks:s.callbacks, sinceLastMs:s.sinceLastMs, accuracyM:s.accuracyM, accepted:s.accepted, rejected:s.rejected, branch:s.branch };
}
for (const [m,want] of [[0,"<100m"],[99.99,"<100m"],[100,"<1km"],[999.9,"<1km"],[1000,"<10km"],[9999.9,"<10km"],[10000,"10km+"],[50000,"10km+"]]) assert.equal(distanceBucket(m),want);
const snap = publicGpsSnapshot({callbacks:3,sinceLastMs:18,accuracyM:7,accepted:2,rejected:1,branch:'maplibre',lon:140.1,lat:35.6,address:'private',query:'private'});
const json = JSON.stringify(snap);
for (const forbidden of ["140.1","35.6","address","query","lon","lat"]) assert.equal(json.includes(forbidden),false,"privacy leak: "+forbidden);
assert.deepEqual(Object.keys(snap).sort(),["accepted","accuracyM","branch","callbacks","rejected","sinceLastMs"].sort());
for (const branch of ["region","maplibre","legacy","none"]) assert.ok(branch);
console.log("PASS: GPS diagnostic privacy fields and distance buckets");