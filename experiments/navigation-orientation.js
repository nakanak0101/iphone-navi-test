// Independent map-orientation state; deliberately not coupled to map camera APIs.
export function normalizeBearing(value) {
  if (!Number.isFinite(value)) return null;
  return ((value % 360) + 360) % 360;
}
export function smoothBearing(from, to, alpha = 0.25) {
  const a = normalizeBearing(from), b = normalizeBearing(to);
  if (a === null || b === null || !Number.isFinite(alpha) || alpha < 0 || alpha > 1) return null;
  return normalizeBearing(a + (((b - a + 540) % 360) - 180) * alpha);
}
const usable = (sample, now, age, accuracy) => sample && Number.isFinite(sample.degrees) &&
  Number.isFinite(sample.timestampMs) && sample.timestampMs <= now && now - sample.timestampMs <= age &&
  Number.isFinite(sample.accuracyDeg) && sample.accuracyDeg >= 0 && sample.accuracyDeg <= accuracy;
export function createOrientationController({ mode = "north-up", follow = false, maxAgeMs = 5000,
  maxAccuracyDeg = 45, maxGpsAccuracyM = 35, minSpeedMps = 2 } = {}) {
  if (!["north-up", "heading-up", "course-up"].includes(mode)) throw new TypeError("Unsupported orientation mode");
  let selected = mode, followOn = !!follow, manual = false, last = 0;
  return {
    get mode() { return selected; }, get follow() { return followOn; }, get manualOverride() { return manual; },
    setMode(next) { if (!["north-up", "heading-up", "course-up"].includes(next)) throw new TypeError("Unsupported orientation mode"); selected = next; if (next === "north-up") last = 0; return this.snapshot(); },
    setFollow(value) { followOn = !!value; if (followOn) manual = false; return this.snapshot(); },
    manualRotate() { manual = true; return this.snapshot(); },
    resumeFollow() { followOn = true; manual = false; return this.snapshot(); },
    recenter() { followOn = true; manual = false; return this.snapshot(); },
    resolve({ heading, course, speedMps = 0, gpsAccuracyM = Infinity, nowMs = Date.now() } = {}) {
      if (selected === "north-up") last = 0;
      else if (selected === "heading-up" && usable(heading, nowMs, maxAgeMs, maxAccuracyDeg)) last = normalizeBearing(heading.degrees);
      else if (selected === "course-up" && Number.isFinite(speedMps) && speedMps >= minSpeedMps &&
        Number.isFinite(gpsAccuracyM) && gpsAccuracyM <= maxGpsAccuracyM &&
        usable(course, nowMs, maxAgeMs, maxAccuracyDeg)) last = normalizeBearing(course.degrees);
      return { bearingDeg: last, cameraRotate: followOn && !manual && selected !== "north-up" };
    },
    snapshot() { return { mode: selected, follow: followOn, manualOverride: manual, bearingDeg: last }; }
  };
}
