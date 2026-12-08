(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.NaviWMM2025 = api;
})(typeof window !== "undefined" ? window : globalThis, function () {
  "use strict";

  const MODEL_EPOCH = 2025.0;
  const MODEL_NAME = "WMM-2025";
  const MODEL_END_UTC = Date.UTC(2029, 11, 31, 23, 59, 59, 999);
  const WGS84_A_KM = 6378.137;
  const WGS84_F = 1 / 298.257223563;
  const WGS84_E2 = WGS84_F * (2 - WGS84_F);
  const GEOMAGNETIC_RADIUS_KM = 6371.2;
  const DEG = Math.PI / 180;
  const MAX_DEGREE = 12;

  function fail(message) { throw new TypeError(message); }

  function parseCoefficients(text) {
    if (typeof text !== "string" || !text.trim()) fail("WMM coefficient text is required");
    const lines = text.replace(/\r/g, "").split("\n").filter(line => line.trim().length);
    if (lines.length !== 93) fail("WMM-2025 COF must contain one header, 90 coefficient rows and two terminators");
    const header = lines[0].trim().split(/\s+/);
    if (header.length < 3 || Number(header[0]) !== MODEL_EPOCH || header[1] !== MODEL_NAME) {
      fail("Unexpected WMM coefficient header");
    }
    const epoch = Number(header[0]);
    if (!Number.isFinite(epoch)) fail("Invalid WMM epoch");

    const g = Array.from({ length: MAX_DEGREE + 1 }, () => Array(MAX_DEGREE + 1).fill(0));
    const h = Array.from({ length: MAX_DEGREE + 1 }, () => Array(MAX_DEGREE + 1).fill(0));
    const dg = Array.from({ length: MAX_DEGREE + 1 }, () => Array(MAX_DEGREE + 1).fill(0));
    const dh = Array.from({ length: MAX_DEGREE + 1 }, () => Array(MAX_DEGREE + 1).fill(0));
    const seen = new Set();

    for (let i = 1; i <= 90; i++) {
      const fields = lines[i].trim().split(/\s+/);
      if (fields.length !== 6) fail("Malformed WMM coefficient row " + i);
      const n = Number(fields[0]), m = Number(fields[1]);
      const values = fields.slice(2).map(Number);
      if (!Number.isInteger(n) || !Number.isInteger(m) || n < 1 || n > MAX_DEGREE || m < 0 || m > n) {
        fail("Invalid WMM degree/order at row " + i);
      }
      const key = n + ":" + m;
      if (seen.has(key)) fail("Duplicate WMM coefficient " + key);
      seen.add(key);
      if (!values.every(Number.isFinite)) fail("Non-finite WMM coefficient at row " + i);
      [g[n][m], h[n][m], dg[n][m], dh[n][m]] = values;
    }
    const expected = (MAX_DEGREE * (MAX_DEGREE + 3)) / 2;
    if (seen.size !== expected) fail("Incomplete WMM coefficient set");
    for (const line of lines.slice(91)) {
      if (!/^9999(?:\s|$)/.test(line.trim())) fail("Missing WMM coefficient terminator");
    }
    return Object.freeze({ epoch, name: header[1], g, h, dg, dh });
  }

  function toDecimalYearUTC(value) {
    const date = value instanceof Date ? value : new Date(value);
    if (!Number.isFinite(date.getTime())) fail("Invalid UTC date");
    const year = date.getUTCFullYear();
    const start = Date.UTC(year, 0, 1);
    const next = Date.UTC(year + 1, 0, 1);
    return year + (date.getTime() - start) / (next - start);
  }

  function schmidtLegendre(sinLatitude, degree) {
    const z = Math.sqrt(Math.max(0, (1 - sinLatitude) * (1 + sinLatitude)));
    const p = Array.from({ length: degree + 1 }, (_, n) => Array(n + 1).fill(0));
    const dp = Array.from({ length: degree + 1 }, (_, n) => Array(n + 1).fill(0));
    p[0][0] = 1;
    if (degree === 0) return { p, dp };
    p[1][0] = sinLatitude;
    dp[1][0] = z;
    const roots = Array.from({ length: 2 * degree + 2 }, (_, i) => Math.sqrt(i));
    const f1 = Array.from({ length: degree + 1 }, () => []);
    const f2 = Array.from({ length: degree + 1 }, () => []);
    for (let n = 2; n <= degree; n++) {
      f1[n][0] = (2 * n - 1) / n;
      f2[n][0] = (n - 1) / n;
      for (let m = 1; m <= n - 2; m++) {
        f1[n][m] = (2 * n - 1) / roots[n + m] / roots[n - m];
        f2[n][m] = roots[n - m - 1] * roots[n + m - 1] / roots[n + m] / roots[n - m];
      }
    }
    let pm1 = sinLatitude, pm2 = 1;
    for (let n = 2; n <= degree; n++) {
      const plm = f1[n][0] * sinLatitude * pm1 - f2[n][0] * pm2;
      p[n][0] = plm;
      dp[n][0] = n * (pm1 - sinLatitude * plm) / z;
      pm2 = pm1; pm1 = plm;
    }
    const scale = 1e-280;
    let pmm = roots[2] * scale;
    let rescale = 1 / scale;
    for (let m = 1; m <= degree - 1; m++) {
      rescale *= z;
      pmm *= roots[2 * m + 1] / roots[2 * m];
      p[m][m] = pmm * rescale / roots[2 * m + 1];
      dp[m][m] = -m * sinLatitude * p[m][m] / z;
      pm2 = pmm / roots[2 * m + 1];
      pm1 = sinLatitude * roots[2 * m + 1] * pm2;
      p[m + 1][m] = pm1 * rescale;
      dp[m + 1][m] = ((pm2 * rescale) * roots[2 * m + 1] -
        sinLatitude * (m + 1) * p[m + 1][m]) / z;
      for (let n = m + 2; n <= degree; n++) {
        const plm = sinLatitude * f1[n][m] * pm1 - f2[n][m] * pm2;
        p[n][m] = plm * rescale;
        dp[n][m] = (roots[n + m] * roots[n - m] * (pm1 * rescale) -
          n * sinLatitude * p[n][m]) / z;
        pm2 = pm1; pm1 = plm;
      }
    }
    if (degree >= 1) {
      rescale *= z;
      pmm /= roots[2 * degree];
      p[degree][degree] = pmm * rescale;
      dp[degree][degree] = -degree * sinLatitude * p[degree][degree] / z;
    }
    return { p, dp };
  }

  function geodeticToSpherical(latitudeDeg, altitudeKm) {
    const phi = latitudeDeg * DEG;
    const sinPhi = Math.sin(phi), cosPhi = Math.cos(phi);
    const rc = WGS84_A_KM / Math.sqrt(1 - WGS84_E2 * sinPhi * sinPhi);
    const p = (rc + altitudeKm) * cosPhi;
    const z = (rc * (1 - WGS84_E2) + altitudeKm) * sinPhi;
    const r = Math.sqrt(p * p + z * z);
    return { phi: Math.asin(z / r), lambda: null, r };
  }

  function normalizeBearing(degrees) {
    return ((degrees % 360) + 360) % 360;
  }

  function create(text) {
    const model = parseCoefficients(text);
    function calculate({ latitude, longitude, altitudeKm = 0, date = new Date() }) {
      if (![latitude, longitude, altitudeKm].every(Number.isFinite)) fail("WMM inputs must be finite numbers");
      if (latitude < -90 || latitude > 90) fail("Latitude must be in [-90, 90]");
      if (longitude < -180 || longitude > 180) fail("Longitude must be in [-180, 180]");
      if (altitudeKm < -1 || altitudeKm > 850) fail("WMM altitude must be in [-1, 850] km above WGS84 ellipsoid");
      const timestamp = date instanceof Date ? date : new Date(date);
      if (!Number.isFinite(timestamp.getTime())) fail("Invalid WMM date");
      const decimalYear = toDecimalYearUTC(timestamp);
      if (decimalYear < MODEL_EPOCH || timestamp.getTime() > MODEL_END_UTC) {
        fail("Date is outside WMM2025 validity (2025.0 through 2029-12-31)");
      }
      const year = toDecimalYearUTC(timestamp);
      const dt = year - model.epoch;
      const { phi, r } = geodeticToSpherical(latitude, altitudeKm);
      const cosPhi = Math.cos(phi);
      const { p, dp } = schmidtLegendre(Math.sin(phi), MAX_DEGREE);
      const lambda = longitude * DEG;
      const sinL = Math.sin(lambda), cosL = Math.cos(lambda);
      const sinML = [0], cosML = [1];
      for (let m = 1; m <= MAX_DEGREE; m++) {
        sinML[m] = sinML[m - 1] * cosL + cosML[m - 1] * sinL;
        cosML[m] = cosML[m - 1] * cosL - sinML[m - 1] * sinL;
      }
      let x = 0, y = 0, z = 0;
      const powerBase = GEOMAGNETIC_RADIUS_KM / r;
      let power = powerBase ** 3;
      for (let n = 1; n <= MAX_DEGREE; n++) {
        const nn = n + 1;
        for (let m = 0; m <= n; m++) {
          const g = model.g[n][m] + dt * model.dg[n][m];
          const h = model.h[n][m] + dt * model.dh[n][m];
          const trig = g * cosML[m] + h * sinML[m];
          x -= power * trig * dp[n][m];
          y += power / cosPhi * m * (g * sinML[m] - h * cosML[m]) * p[n][m];
          z -= nn * power * trig * p[n][m];
        }
        power *= powerBase;
      }
      const delta = phi - latitude * DEG;
      const xNorth = x * Math.cos(delta) - z * Math.sin(delta);
      const yEast = y;
      const zDown = x * Math.sin(delta) + z * Math.cos(delta);
      const horizontal = Math.hypot(xNorth, yEast);
      const total = Math.hypot(horizontal, zDown);
      const declination = horizontal < 1e-9 ? null : Math.atan2(yEast, xNorth) / DEG;
      return Object.freeze({
        model: model.name, decimalYear: year,
        x: xNorth, y: yEast, z: zDown,
        horizontal, total,
        inclination: Math.atan2(zDown, horizontal) / DEG,
        declination,
      });
    }
    return Object.freeze({ model: model.name, epoch: model.epoch, calculate });
  }

  function magneticToTrueBearing(magneticBearing, declinationEastPositive) {
    if (!Number.isFinite(magneticBearing) || !Number.isFinite(declinationEastPositive)) {
      fail("Bearing and declination must be finite numbers");
    }
    return normalizeBearing(magneticBearing + declinationEastPositive);
  }

  return Object.freeze({
    MODEL_NAME, MODEL_EPOCH, MAX_DEGREE,
    parseCoefficients, toDecimalYearUTC, create, magneticToTrueBearing,
    normalizeBearing,
  });
});
