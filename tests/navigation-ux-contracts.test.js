import assert from "node:assert/strict";

// Pure GPS/orientation contracts. This module is intentionally independent of
// the app's current map controller until its source is inspected.
const normalizeBearing = (value) => {
  if (!Number.isFinite(value)) return null;
  return ((value % 360) + 360) % 360;
};

const angularDelta = (from, to) => {
  const a = normalizeBearing(from);
  const b = normalizeBearing(to);
  if (a === null || b === null) return null;
  return ((b - a + 540) % 360) - 180;
};

const smoothBearing = (from, to, alpha = 1) => {
  const a = normalizeBearing(from);
  const d = angularDelta(from, to);
  if (a === null || d === null || !Number.isFinite(alpha) || alpha < 0 || alpha > 1) return null;
  return normalizeBearing(a + d * alpha);
};

const chooseBearing = ({ mode, heading, course, speedMps = 0, accuracyM = Infinity,
  nowMs = Date.now(), maxAgeMs = 5000, maxAccuracyM = 35, minSpeedMps = 2 }) => {
  if (mode === "north-up") return 0;
  const usable = (sample) => sample && Number.isFinite(sample.degrees) &&
    Number.isFinite(sample.timestampMs) && nowMs >= sample.timestampMs &&
    nowMs - sample.timestampMs <= maxAgeMs &&
    Number.isFinite(sample.accuracyDeg) && sample.accuracyDeg >= 0 &&
    sample.accuracyDeg <= 45;
  if (mode === "heading-up" && usable(heading)) return normalizeBearing(heading.degrees);
  if (mode === "course-up" && Number.isFinite(speedMps) && speedMps >= minSpeedMps &&
      Number.isFinite(accuracyM) && accuracyM <= maxAccuracyM && usable(course)) {
    return normalizeBearing(course.degrees);
  }
  return null;
};

const validPoint = (p) => p && Number.isFinite(p.timestampMs) &&
  Number.isFinite(p.latitude) && p.latitude >= -90 && p.latitude <= 90 &&
  Number.isFinite(p.longitude) && p.longitude >= -180 && p.longitude <= 180 &&
  Number.isFinite(p.accuracyM) && p.accuracyM >= 0;

const haversineMeters = (a, b) => {
  if (!validPoint(a) || !validPoint(b)) return null;
  const rad = Math.PI / 180;
  const dLat = (b.latitude - a.latitude) * rad;
  let dLon = (b.longitude - a.longitude) * rad;
  if (dLon > Math.PI) dLon -= 2 * Math.PI;
  if (dLon < -Math.PI) dLon += 2 * Math.PI;
  const lat1 = a.latitude * rad, lat2 = b.latitude * rad;
  const h = Math.sin(dLat / 2) ** 2 +
    Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLon / 2) ** 2;
  return 6371008.8 * 2 * Math.atan2(Math.sqrt(h), Math.sqrt(Math.max(0, 1 - h)));
};

const makeTrack = (options = {}) => {
  const { maxGapMs = 120000, maxSpeedMps = 70 } = options;
  let segmentId = 0, previous = null, distanceM = 0, sequence = 0;
  const segments = [[]];
  const append = (point) => {
    if (!validPoint(point)) return { accepted: false, reason: "invalid" };
    if (previous && point.timestampMs <= previous.timestampMs) {
      return { accepted: false, reason: "out-of-order" };
    }
    let gap = false;
    if (previous) {
      const elapsed = (point.timestampMs - previous.timestampMs) / 1000;
      const d = haversineMeters(previous, point);
      if (elapsed > maxGapMs / 1000) gap = true;
      else if (elapsed > 0 && d / elapsed > maxSpeedMps) {
        return { accepted: false, reason: "implausible-jump" };
      } else distanceM += d;
    }
    if (gap) {
      segmentId++;
      segments.push([]);
      previous = null;
    }
    const record = { ...point, segmentId, sequence: sequence++ };
    segments[segmentId].push(record);
    previous = record;
    return { accepted: true, gap, record };
  };
  const breakSegment = () => {
    if (segments[segmentId].length) {
      segmentId++;
      segments.push([]);
    }
    previous = null;
  };
  return {
    append, breakSegment,
    snapshot: () => ({ segments: segments.filter(s => s.length).map(s => s.slice()), distanceM })
  };
};

// North-up must ignore all heading/course updates.
for (const angle of [0, 45, 180, 359, 720, NaN]) {
  assert.equal(chooseBearing({ mode: "north-up", heading: { degrees: angle } }), 0);
}
assert.equal(normalizeBearing(360), 0);
assert.equal(normalizeBearing(-1), 359);
assert.equal(normalizeBearing(721), 1);
assert.equal(normalizeBearing(Infinity), null);
assert.equal(smoothBearing(359, 1, 0.5), 0);
assert.equal(smoothBearing(1, 359, 0.5), 0);
assert.equal(smoothBearing(0, 90, 2), null);

const now = 100000;
assert.equal(chooseBearing({ mode: "heading-up", nowMs: now,
  heading: { degrees: 123, timestampMs: now - 1000, accuracyDeg: 5 } }), 123);
assert.equal(chooseBearing({ mode: "heading-up", nowMs: now,
  heading: { degrees: 123, timestampMs: now - 6000, accuracyDeg: 5 } }), null);
assert.equal(chooseBearing({ mode: "course-up", nowMs: now, speedMps: 0.2, accuracyM: 5,
  course: { degrees: 90, timestampMs: now, accuracyDeg: 5 } }), null);
assert.equal(chooseBearing({ mode: "course-up", nowMs: now, speedMps: 5, accuracyM: 50,
  course: { degrees: 90, timestampMs: now, accuracyDeg: 5 } }), null);
assert.equal(chooseBearing({ mode: "course-up", nowMs: now, speedMps: 5, accuracyM: 5,
  course: { degrees: 90, timestampMs: now, accuracyDeg: 5 } }), 90);

const point = (timestampMs, latitude, longitude, accuracyM = 5) =>
  ({ timestampMs, latitude, longitude, accuracyM });
assert.equal(validPoint(point(1, -90, -180)), true);
assert.equal(validPoint(point(1, 90, 180)), true);
assert.equal(validPoint(point(1, 90.01, 0)), false);
assert.equal(validPoint(point(1, 0, 0, -1)), false);
assert.ok(haversineMeters(point(1, 0, 0), point(2, 0, 0.001)) > 100);
assert.equal(haversineMeters(point(1, 0, 0), point(2, 0, 0)), 0);
assert.ok(haversineMeters(point(1, 0, 179.9), point(2, 0, -179.9)) < 23000);

const track = makeTrack();
assert.equal(track.append(point(1000, 35, 140)).accepted, true);
assert.equal(track.append(point(2000, 35, 140.0001)).accepted, true);
assert.equal(track.append(point(3000, 35, 140.0002)).accepted, true);
const distanceBeforeGap = track.snapshot().distanceM;
assert.ok(distanceBeforeGap > 0);
assert.equal(track.append(point(2500, 35, 140.0003)).reason, "out-of-order");
assert.equal(track.append(point(500000, 35, 140.0004)).gap, true);
const afterGap = track.snapshot();
assert.equal(afterGap.segments.length, 2);
assert.ok(Math.abs(afterGap.distanceM - distanceBeforeGap) < 0.01,
  "distance must not bridge a gap");
track.breakSegment();
assert.equal(track.snapshot().segments.length, 2);

const jumpTrack = makeTrack({ maxSpeedMps: 70 });
jumpTrack.append(point(1000, 35, 140));
assert.equal(jumpTrack.append(point(2000, 36, 141)).reason, "implausible-jump");


const assertHeadingRejects = (sample, opts = {}) => chooseBearing({
  mode: "heading-up", nowMs: 50000, heading: sample, ...opts
});
assert.equal(assertHeadingRejects({ degrees: 10, timestampMs: 50001, accuracyDeg: 2 }), null,
  "future-dated compass sample must be rejected");
assert.equal(assertHeadingRejects({ degrees: 10, timestampMs: 49999, accuracyDeg: 46 }), null,
  "poor compass accuracy must be rejected");
assert.equal(assertHeadingRejects({ degrees: 10, timestampMs: 49999, accuracyDeg: 2 }, { maxAgeMs: 0 }), null);
assert.equal(chooseBearing({ mode: "course-up", nowMs: now, speedMps: 2, accuracyM: 35,
  course: { degrees: -1, timestampMs: now, accuracyDeg: 45 } }), 359,
  "valid course boundary values should normalize");
assert.equal(chooseBearing({ mode: "course-up", nowMs: now, speedMps: 1.99, accuracyM: 35,
  course: { degrees: 180, timestampMs: now, accuracyDeg: 1 } }), null,
  "speed below threshold must not rotate map");

const edgeCaseTrack = makeTrack({ maxGapMs: 500000, maxSpeedMps: 70 });
edgeCaseTrack.append(point(1000, 0, 179.9));
assert.equal(edgeCaseTrack.append(point(400000, 0, -179.9)).accepted, true,
  "antimeridian crossing should be accepted as a short movement");
const edgeDistance = edgeCaseTrack.snapshot().distanceM;
assert.ok(edgeDistance > 20000 && edgeDistance < 23000,
  "antimeridian distance must use the short geodesic path");
edgeCaseTrack.breakSegment();
assert.equal(edgeCaseTrack.append(point(2000, 0, -179.8)).accepted, true,
  "new segment may restart its timestamp sequence");
assert.equal(edgeCaseTrack.snapshot().segments.length, 2);

const accuracyTrack = makeTrack();
assert.equal(accuracyTrack.append(point(1000, 35, 140, 1000)).accepted, true,
  "degraded accuracy stays observable rather than being silently discarded");
assert.equal(accuracyTrack.snapshot().segments[0][0].accuracyM, 1000);

console.log("navigation-ux-contracts: PASS");
