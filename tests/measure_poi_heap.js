// Usage: node --expose-gc measure_poi_heap.js <poi.json.gz>
"use strict";
const fs = require("node:fs"), zlib = require("node:zlib");
const file = process.argv[2];
if (!file) throw new Error("Missing POI gzip path");
const bytes = zlib.gunzipSync(fs.readFileSync(file));
const records = JSON.parse(bytes.toString("utf8"));
if (global.gc) global.gc();
const memory = process.memoryUsage();
console.log(JSON.stringify({
  records: records.length,
  expandedBytes: bytes.byteLength,
  heapUsedBytesAfterGc: memory.heapUsed,
  heapUsedMiBAfterGc: Number((memory.heapUsed / 1048576).toFixed(1)),
  rssBytes: memory.rss,
  rssMiBAfterParse: Number((memory.rss / 1048576).toFixed(1)),
  measurement: "Node/V8 only; not iOS Safari or WebKit process memory"
}, null, 2));
