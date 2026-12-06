const assert = require("node:assert/strict");

const SIZE = 0.005;
let seed = 0x12345678;
function random() {
  seed = (seed * 1664525 + 1013904223) >>> 0;
  return seed / 0x100000000;
}

function legacyCellSet(a, b) {
  const minLon = Math.min(a.lon, b.lon), maxLon = Math.max(a.lon, b.lon);
  const minLat = Math.min(a.lat, b.lat), maxLat = Math.max(a.lat, b.lat);
  const x0 = Math.floor(minLon / SIZE), x1 = Math.floor(maxLon / SIZE);
  const y0 = Math.floor(minLat / SIZE), y1 = Math.floor(maxLat / SIZE);
  const cells = [];
  if ((x1 - x0 + 1) * (y1 - y0 + 1) <= 64) {
    for (let x = x0; x <= x1; x++) {
      for (let y = y0; y <= y1; y++) cells.push(x + ":" + y);
    }
  } else {
    const steps = Math.max(2, Math.ceil(Math.max(maxLon - minLon, maxLat - minLat) / (SIZE * 0.5)));
    for (let i = 0; i <= steps; i++) {
      const t = i / steps;
      const lon = a.lon + (b.lon - a.lon) * t;
      const lat = a.lat + (b.lat - a.lat) * t;
      const x = Math.floor(lon / SIZE), y = Math.floor(lat / SIZE);
      for (let dx = -1; dx <= 1; dx++) {
        for (let dy = -1; dy <= 1; dy++) cells.push((x + dx) + ":" + (y + dy));
      }
    }
  }
  return new Set(cells);
}

function optimizedCellSet(a, b) {
  const minLon = Math.min(a.lon, b.lon), maxLon = Math.max(a.lon, b.lon);
  const minLat = Math.min(a.lat, b.lat), maxLat = Math.max(a.lat, b.lat);
  const x0 = Math.floor(minLon / SIZE), x1 = Math.floor(maxLon / SIZE);
  const y0 = Math.floor(minLat / SIZE), y1 = Math.floor(maxLat / SIZE);
  const area = (x1 - x0 + 1) * (y1 - y0 + 1);
  const keys = new Set();
  if (area <= 64) {
    for (let x = x0; x <= x1; x++) {
      for (let y = y0; y <= y1; y++) keys.add(x + ":" + y);
    }
  } else {
    const steps = Math.max(2, Math.ceil(Math.max(maxLon - minLon, maxLat - minLat) / (SIZE * 0.5)));
    for (let i = 0; i <= steps; i++) {
      const t = i / steps;
      const lon = a.lon + (b.lon - a.lon) * t;
      const lat = a.lat + (b.lat - a.lat) * t;
      const x = Math.floor(lon / SIZE), y = Math.floor(lat / SIZE);
      for (let dx = -1; dx <= 1; dx++) {
        for (let dy = -1; dy <= 1; dy++) keys.add((x + dx) + ":" + (y + dy));
      }
    }
  }
  return keys;
}

let shortCases = 0, longCases = 0;
for (let i = 0; i < 10000; i++) {
  const a = { lon: 138 + random() * 4, lat: 33 + random() * 4 };
  const scale = i % 4 === 0 ? 2 : i % 4 === 1 ? 0.02 : i % 4 === 2 ? 0.001 : 0.00001;
  const b = {
    lon: a.lon + (random() * 2 - 1) * scale,
    lat: a.lat + (random() * 2 - 1) * scale
  };
  const legacy = legacyCellSet(a, b);
  const optimized = optimizedCellSet(a, b);
  assert.equal(optimized.size, legacy.size, "indexed cell count must remain identical");
  for (const key of legacy) assert(optimized.has(key), "optimized index omitted a legacy cell");
  if ((Math.floor(Math.max(a.lon, b.lon) / SIZE) - Math.floor(Math.min(a.lon, b.lon) / SIZE) + 1) *
      (Math.floor(Math.max(a.lat, b.lat) / SIZE) - Math.floor(Math.min(a.lat, b.lat) / SIZE) + 1) <= 64) shortCases++;
  else longCases++;
}
console.log(`PASS: old/new spatial-index cell sets identical for 10,000 deterministic segments (${shortCases} short, ${longCases} long)`);
