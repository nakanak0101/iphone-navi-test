import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import WMM from "../../experiments/wmm2025/wmm2025.js";

const cof = fs.readFileSync(new URL("../../experiments/wmm2025/WMM.COF", import.meta.url), "utf8");
const wmm = WMM.create(cof);

// NOAA/NCEI Table 6 point tests. Published values rounded to the shown precision.
const vectors = [
  [2025.0,0,80,0,6521.6,145.9,54791.5,6523.2,55178.5,83.21,1.28],
  [2025.0,0,0,120,39677.8,-109.6,-10580.2,39677.9,41064.3,-14.93,-0.16],
  [2025.0,0,-80,240,6117.5,15751.9,-52022.5,16898.1,54698.2,-72,68.78],
  [2025.0,100,80,0,6216,92.4,52598.8,6216.7,52964.9,83.26,0.85],
  [2025.0,100,0,120,37688.6,-96.2,-10152.1,37688.7,39032.1,-15.08,-0.15],
  [2025.0,100,-80,240,5907.6,14780.3,-49540.7,15917.1,52035,-72.19,68.21],
  [2027.5,0,80,0,6500.8,294.5,54869.4,6507.5,55253.9,83.24,2.59],
  [2027.5,0,0,120,39701.6,-167.4,-10381.8,39702.0,41036.9,-14.65,-0.24],
  [2027.5,0,-80,240,6200.7,15730.3,-51783.7,16908.3,54474.2,-71.92,68.49],
  [2027.5,100,80,0,6196.7,233.8,52670.5,6201.1,53034.3,83.29,2.16],
  [2027.5,100,0,120,37711.5,-148.7,-9969.8,37711.8,39007.4,-14.81,-0.23],
  [2027.5,100,-80,240,5984,14760.1,-49317.7,15927,51825.7,-72.1,67.93],
];

test("WMM coefficient file parses as complete WMM-2025", () => {
  assert.equal(wmm.model, "WMM-2025");
  assert.equal(wmm.epoch, 2025);
  assert.equal(WMM.parseCoefficients(cof).g[1][0], -29351.8);
});

test("NOAA Table 6 output vectors match published rounded values", () => {
  for (const row of vectors) {
    const [year,height,lat,lon,x,y,z,h,f,i,d] = row;
    const date = new Date(Date.UTC(Math.floor(year), 0, 1) +
      (year % 1) * (Date.UTC(Math.floor(year)+1,0,1)-Date.UTC(Math.floor(year),0,1)));
    const got = wmm.calculate({latitude:lat,longitude:lon,altitudeKm:height,date});
    for (const [actual, expected, precision] of [
      [got.x,x,0.11],[got.y,y,0.11],[got.z,z,0.11],
      [got.horizontal,h,0.11],[got.total,f,0.11],
      [got.inclination,i,0.011],[got.declination,d,0.011],
    ]) assert.ok(Math.abs(actual-expected) <= precision,
      `year=${year} h=${height} lat=${lat} lon=${lon}: got ${actual}, expected ${expected}`);
  }
});

test("UTC decimal year uses actual leap-year length", () => {
  assert.equal(WMM.toDecimalYearUTC(new Date("2024-01-01T00:00:00.000Z")), 2024);
  assert.equal(WMM.toDecimalYearUTC(new Date("2025-01-01T00:00:00.000Z")), 2025);
  assert.ok(Math.abs(WMM.toDecimalYearUTC(new Date("2024-07-02T00:00:00.000Z")) - 2024.5) < 1e-12);
});

test("coordinates, altitude, date and non-finite inputs fail closed", () => {
  const good = {latitude:35,longitude:140,date:new Date("2026-01-01T00:00:00Z")};
  assert.throws(() => wmm.calculate({...good,latitude:91}), /Latitude/);
  assert.throws(() => wmm.calculate({...good,longitude:181}), /Longitude/);
  assert.throws(() => wmm.calculate({...good,altitudeKm:851}), /altitude/);
  assert.throws(() => wmm.calculate({...good,latitude:NaN}), /finite/);
  assert.throws(() => wmm.calculate({...good,date:new Date("2030-01-01T00:00:00Z")}), /validity/);
  assert.throws(() => wmm.calculate({...good,date:new Date("2024-12-31T00:00:00Z")}), /validity/);
});

test("declination correction uses east-positive signed convention", () => {
  assert.equal(WMM.magneticToTrueBearing(10, 5), 15);
  assert.equal(WMM.magneticToTrueBearing(10, -15), 355);
  assert.equal(WMM.magneticToTrueBearing(359, 2), 1);
  assert.throws(() => WMM.magneticToTrueBearing(NaN, 0), /finite/);
});

test("coefficient parser rejects malformed and incomplete data", () => {
  assert.throws(() => WMM.parseCoefficients(cof.replace("WMM-2025", "WMM-2020")), /header/);
  assert.throws(() => WMM.parseCoefficients(cof.split("\n").slice(0, 20).join("\n")), /93/);
});
