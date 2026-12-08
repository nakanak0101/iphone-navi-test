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

/**
 * Convert an Apple Safari magnetic compass heading to true-north bearing.
 * Declination uses the signed convention: east positive, west negative.
 */
export function magneticToTrueBearing(magneticBearingDeg, declinationDeg) {
  if (!Number.isFinite(magneticBearingDeg) || !Number.isFinite(declinationDeg)) return null;
  return normalizeBearing(magneticBearingDeg + declinationDeg);
}

/**
 * Adapt iOS Safari DeviceOrientationEvent compass fields to a true-north sample.
 * A valid, current declination must be supplied by a location/date-aware model.
 * This deliberately does not fall back to alpha, which is not a real-world heading.
 */
export function safariCompassEventToTrueHeading(event, {
  declinationDeg,
  timestampMs = Date.now(),
  maxAccuracyDeg = 45
} = {}) {
  if (!event || !Number.isFinite(timestampMs) ||
      !Number.isFinite(declinationDeg) ||
      !Number.isFinite(maxAccuracyDeg) || maxAccuracyDeg < 0) return null;
  const magneticHeading = event.webkitCompassHeading;
  const compassAccuracy = event.webkitCompassAccuracy;
  // Apple documents negative webkitCompassHeading as invalid and -1 accuracy as uncalibrated.
  if (!Number.isFinite(magneticHeading) || magneticHeading < 0 ||
      !Number.isFinite(compassAccuracy) || compassAccuracy < 0 ||
      compassAccuracy > maxAccuracyDeg) return null;
  const degrees = magneticToTrueBearing(magneticHeading, declinationDeg);
  if (degrees === null) return null;
  return {
    degrees,
    timestampMs,
    accuracyDeg: compassAccuracy,
    magneticDegrees: normalizeBearing(magneticHeading),
    declinationDeg,
    reference: "true"
  };
}

/**
 * Request absolute (magnetometer-backed) orientation permission.
 * Call this synchronously from a direct user gesture handler, before awaiting
 * unrelated work. The returned rejection is intentionally left to the caller.
 */
export function requestSafariAbsoluteCompassPermission(
  DeviceOrientationEventCtor = globalThis.DeviceOrientationEvent
) {
  if (typeof DeviceOrientationEventCtor !== "function") return Promise.resolve("unavailable");
  const requestPermission = DeviceOrientationEventCtor.requestPermission;
  if (typeof requestPermission !== "function") return Promise.resolve("not-required");
  try {
    // The request is invoked immediately so transient user activation is preserved.
    return Promise.resolve(requestPermission.call(DeviceOrientationEventCtor, true));
  } catch (error) {
    return Promise.reject(error);
  }
}
const usable = (sample, now, age, accuracy) => sample && Number.isFinite(sample.degrees) &&
  Number.isFinite(sample.timestampMs) && sample.timestampMs <= now && now - sample.timestampMs <= age &&
  Number.isFinite(sample.accuracyDeg) && sample.accuracyDeg >= 0 && sample.accuracyDeg <= accuracy;
export function createOrientationController({ mode = "north-up", follow = false, maxAgeMs = 5000,
  maxAccuracyDeg = 45, maxGpsAccuracyM = 35, minSpeedMps = 2, smoothingAlpha = 0.25 } = {}) {
  if (!["north-up", "heading-up", "course-up"].includes(mode)) throw new TypeError("Unsupported orientation mode");
  if (!Number.isFinite(smoothingAlpha) || smoothingAlpha < 0 || smoothingAlpha > 1) {
    throw new RangeError("smoothingAlpha must be between 0 and 1");
  }
  let selected = mode, followOn = !!follow, manual = false, last = 0, hasBearing = false;
  return {
    get mode() { return selected; }, get follow() { return followOn; }, get manualOverride() { return manual; },
    setMode(next) {
      if (!["north-up", "heading-up", "course-up"].includes(next)) throw new TypeError("Unsupported orientation mode");
      if (next !== selected) hasBearing = false;
      selected = next;
      if (next === "north-up") { last = 0; hasBearing = false; }
      return this.snapshot();
    },
    setFollow(value) { followOn = !!value; if (followOn) manual = false; return this.snapshot(); },
    manualRotate() { manual = true; return this.snapshot(); },
    resumeFollow() { followOn = true; manual = false; return this.snapshot(); },
    recenter() { followOn = true; manual = false; return this.snapshot(); },
    resolve({ heading, course, speedMps = 0, gpsAccuracyM = Infinity, nowMs = Date.now() } = {}) {
      let sample = null;
      if (selected === "north-up") {
        last = 0;
        hasBearing = false;
      } else if (selected === "heading-up" && usable(heading, nowMs, maxAgeMs, maxAccuracyDeg)) {
        sample = heading;
      } else if (selected === "course-up" && Number.isFinite(speedMps) && speedMps >= minSpeedMps &&
        Number.isFinite(gpsAccuracyM) && gpsAccuracyM <= maxGpsAccuracyM &&
        usable(course, nowMs, maxAgeMs, maxAccuracyDeg)) {
        sample = course;
      }
      if (sample) {
        const nextBearing = normalizeBearing(sample.degrees);
        last = hasBearing ? smoothBearing(last, nextBearing, smoothingAlpha) : nextBearing;
        hasBearing = true;
      }
      return { bearingDeg: last, cameraRotate: followOn && !manual && selected !== "north-up" };
    },
    snapshot() { return { mode: selected, follow: followOn, manualOverride: manual, bearingDeg: last }; }
  };
}
